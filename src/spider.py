import random
from time import monotonic, sleep
from typing import Any

import requests
from bs4 import BeautifulSoup

from src.common import REQUEST_CONFIG, get_headers, log


class RateLimiter:
    """令牌桶算法实现的限频器，防止请求过于频繁被识别"""

    def __init__(self, rate: float, capacity: int = 5):
        """
        Args:
            rate: 每秒生成的令牌数（每秒允许的请求数）
            capacity: 令牌桶容量（允许的突发请求数）
        """
        self.rate = rate
        self.capacity = capacity
        self.tokens = capacity
        # monotonic 不受系统校时/NTP 跳变影响，令牌计时不会被突然拨动
        self.last_time = monotonic()

    def acquire(self):
        """获取一个令牌，如果令牌不足则等待"""
        # 仅限单线程流水线使用（当前唯一的调用方 MovieSpider 就是单线程），无需加锁
        now = monotonic()
        elapsed = now - self.last_time
        # 计算新生成的令牌数
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
        self.last_time = now

        if self.tokens < 1:
            # 令牌不足，计算等待时间
            wait_time = (1 - self.tokens) / self.rate
            sleep(wait_time)
            self.tokens = 0
        else:
            # 消耗一个令牌
            self.tokens -= 1


class MovieSpider:
    def __init__(self):
        self.url = REQUEST_CONFIG['url_douban_top250']
        self.timeout = REQUEST_CONFIG['request_timeout']
        self.page_size = REQUEST_CONFIG['page_size']
        self.total_size = REQUEST_CONFIG['total_size']
        self.min_delay = REQUEST_CONFIG['min_delay']
        self.max_delay = REQUEST_CONFIG['max_delay']
        self.retry_times = REQUEST_CONFIG['retry_times']
        self.retry_interval = REQUEST_CONFIG['retry_interval']
        # 会话复用底层 TCP 连接（keep-alive），避免每个请求重新握手
        self.session = requests.Session()
        # 初始化限频器
        self.rate_limiter = RateLimiter(
            rate=REQUEST_CONFIG['rate_limit'],
            capacity=3
        )

    def fetch_movie_list(self) -> list[dict[str, Any]]:
        """获取豆瓣Top250电影列表，抓取结果必须通过完整性校验"""
        movie_list = []
        for i in range(0, self.total_size, self.page_size):
            page_num = i // self.page_size + 1
            movies = self._fetch_page(i, page_num)
            if movies:
                movie_list.extend(movies)
            # 随机延迟，模拟人类行为（2-5秒之间）
            if i + self.page_size < self.total_size:  # 最后一次请求不需要延迟
                delay = random.uniform(self.min_delay, self.max_delay)
                log(f"Waiting {delay:.2f}s before next request...")
                sleep(delay)
        # 不完整的抓取绝不能当作真实榜单参与 diff，
        # 否则短暂的反爬页/截断响应会被误判成大批电影"退出榜单"
        self._validate_movie_list(movie_list)
        return movie_list

    def _validate_movie_list(self, movie_list: list[dict[str, Any]]) -> None:
        """校验抓取结果完整性：数量、排名唯一且恰好为 1..250、id 无重复。"""
        expected = self.total_size
        if len(movie_list) != expected:
            raise RuntimeError(
                f"Incomplete fetch: expected {expected} movies, got {len(movie_list)}. "
                f"Refusing to diff against partial data."
            )
        try:
            ranks = [int(movie['rank']) for movie in movie_list]
        except (KeyError, TypeError, ValueError) as e:
            raise RuntimeError(f"Invalid rank value in fetched movies: {e}") from e
        if sorted(ranks) != list(range(1, expected + 1)):
            raise RuntimeError(
                f"Invalid rank sequence: expected exactly 1..{expected} with no gaps "
                f"or duplicates, got {len(set(ranks))} unique ranks"
            )
        ids = [movie['id'] for movie in movie_list]
        if len(set(ids)) != expected:
            raise RuntimeError(
                f"Duplicate movie ids detected: {len(ids)} entries but "
                f"{len(set(ids))} unique ids"
            )

    def _fetch_page(self, start: int, page_num: int) -> list[dict[str, Any]]:
        """获取单页电影数据"""
        params = {'start': str(start), 'filter': ''}
        last_error = None
        for attempt in range(self.retry_times):
            try:
                # 通过限频器控制请求速率
                self.rate_limiter.acquire()
                log(f"Fetching page {page_num}... (attempt {attempt + 1}/{self.retry_times})")
                response = self.session.get(
                    self.url,
                    params=params,
                    # 每次请求单独传头以保持 UA 轮换；不把 headers 烧进 session（那会固定首次的 UA）
                    headers=get_headers(),
                    timeout=self.timeout
                )
                if response.status_code == 200:
                    movies = self._parse_page(response.text)
                    if movies:
                        return movies
                    last_error = f"Page {page_num} parsed 0 movies (possibly anti-crawler page)"
                    log(last_error)
                else:
                    last_error = f"Request failed with status code: {response.status_code}"
                    log(last_error)
            except (ValueError, requests.RequestException) as e:
                last_error = f"Error on page {page_num}: {str(e)}"
                log(last_error)
            # 退避重试：每次重试间隔递增
            if attempt < self.retry_times - 1:
                sleep(self.retry_interval * (attempt + 1))
        raise RuntimeError(f"Failed to fetch page {page_num} after {self.retry_times} retries. Last error: {last_error}")

    def _parse_page(self, html: str) -> list[dict[str, Any]]:
        """解析页面HTML"""
        movies = []
        soup = BeautifulSoup(html, 'html.parser')
        grid = soup.find('ol', class_='grid_view')
        if grid is None:
            # 豆瓣返回了非预期页面（反爬验证、封禁等）
            title = soup.find('title')
            title_text = title.get_text(strip=True) if title else 'unknown'
            raise ValueError(f"Page structure unexpected (title: {title_text}), possibly blocked by anti-crawler")
        items = grid.find_all('div', class_='item')

        for item in items:
            movie = self._parse_movie_item(item)
            movies.append(movie)
        return movies

    def _parse_movie_item(self, item: BeautifulSoup) -> dict[str, Any]:
        """解析单个电影数据"""
        # 有意的重试不对称：页面级异常（_parse_page 抛出的 ValueError，如反爬页）会走 3 次重试，
        # 而这里的单条条目解析错误（AttributeError/KeyError）不做重试，直接让本次运行失败。
        # 原因：缺条目的页面过不了 1..250 完整性校验，静默降级毫无意义；且流水线先写 README、
        # 再写 diff 记录、最后落 state，硬失败是安全的，下次运行会整体重试。
        item_pic = item.find('div', class_='pic')
        item_info = item.find('div', class_='info').find('div', class_='hd')
        movie_link = item_info.a['href'].strip('/')

        return {
            'rank': item_pic.em.text.strip(),
            'pic': item_pic.a.img['src'],
            'name': item_info.a.span.text.strip(),
            'link': movie_link,
            'score': item.find('div', class_='info').find('div', class_='bd')
                        .find('span', class_='rating_num').text,
            'id': movie_link.split('/')[-1]
        }