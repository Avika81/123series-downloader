import html
import logging
import re
import subprocess
import sys
import time
import requests
import seleniumwire.request
import undetected_chromedriver
import seleniumwire.undetected_chromedriver as webdriver

# replace with above if undetected is not your thing
# from seleniumwire import webdriver
from seleniumwire.inspect import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from typing import Optional

from my_series import *


class DownloadLinkDoesNotExist(Exception):
    pass


class DidNotFindDownloadLink(Exception):
    pass


class WebDriver(webdriver.Chrome):
    def __init__(self) -> None:
        self._closed = False
        options = Options()
        options.add_argument("--headless=new")
        logging.getLogger("seleniumwire").setLevel(logging.WARNING)
        options.add_argument("--ignore-certificate-errors")

        super(WebDriver, self).__init__(
            version_main=self._installed_chrome_version(),
            options=options,
        )
        # Ad providers occasionally never finish loading. Do not let one of them
        # block the whole series indefinitely.
        self.set_page_load_timeout(45)
        print("Started webdriver.")

    def quit(self) -> None:
        """Close Selenium Wire only once.

        undetected-chromedriver calls quit again from __del__. Selenium Wire's
        proxy is not safe to shut down twice on Windows and otherwise emits a
        noisy "handle is invalid" traceback.
        """
        if self._closed:
            return
        self._closed = True
        try:
            super().quit()
        except OSError:
            pass

    @staticmethod
    def _installed_chrome_version() -> Optional[int]:
        """Major version of the locally installed Chrome, so undetected_chromedriver
        downloads a matching driver. None = let it fall back to the latest stable."""
        chrome = undetected_chromedriver.find_chrome_executable()
        if not chrome:
            return None

        if sys.platform.startswith("win"):
            # chrome.exe --version prints nothing on Windows, read the file version instead.
            command = (
                "powershell -NoProfile -Command "
                f"\"(Get-Item '{chrome}').VersionInfo.ProductVersion\""
            )
        else:
            command = f'"{chrome}" --version'

        try:
            version = subprocess.check_output(
                command, shell=True, stderr=subprocess.DEVNULL, text=True
            )
        except (subprocess.SubprocessError, OSError):
            return None

        match = re.search(r"(\d+)\.\d+\.\d+", version)
        return int(match.group(1)) if match else None


class GetDownloadLink:
    def __init__(self):
        self.driver = WebDriver()

    def _wait_for_download_url(self) -> seleniumwire.request.Request:
        return self.driver.wait_for_request(
            r"\.m3u8(?:\?|$)|(?=.*lightningbolts)(?=.*m3u8)",
            timeout=15,
        )

    def close(self) -> None:
        self.driver.quit()

    @staticmethod
    def _site_name(url):
        return url.split("//")[1].split(".")[0]

    def _get_download_link_unknown(self, url):
        raise DownloadLinkDoesNotExist(f"The site - {url} is unknown")

    def get_subtitles_link(self, url) -> Optional[str]:
        del self.driver.requests
        print(f"Getting subtitles from {self._site_name(url)}")

        # For example, calls "__get_url_123series(url), if none exists for site returns none."
        return getattr(
            self, f"_get_subtitles_{self._site_name(url)}", lambda url: None
        )(url)

    def get_download_link(self, url) -> seleniumwire.request.Request:
        del self.driver.requests  # clean old requests.
        print(f"Getting link from {url} - {self._site_name(url)}")
        return getattr(
            self,
            f"_get_download_link_{self._site_name(url)}",
            self._get_download_link_unknown,
        )(url)

    """
    These function names are important, it is called with getattr(self, "<func_name>_<site_name>").
    To add support for another site (new_site), one needs to implement _get_download_link_new_site, 
        if there are subtitles also _get_subtitles_new_site.
    """

    def _get_download_link_9animetv(self, url) -> seleniumwire.request.Request:
        self.driver.get(url)
        return self.driver.wait_for_request(
            "index-f[12]-v1-a1.m3u8",
            timeout=15,
        )

    def _get_subtitles_9animetv(self, url) -> Optional[str]:
        self.driver.get(url)
        try:
            return self.driver.wait_for_request(
                "eng.*\\.vtt",
                timeout=15,
            ).url
        except TimeoutException:
            print(
                "Did not found explicit english for {url}, downloading the first it is usually english ;)"
            )
            return self.driver.wait_for_request(
                "\\.vtt",
                timeout=1,
            ).url

    def _get_download_link_gomovie123(self, url) -> seleniumwire.request.Request:
        self.driver.get(url)
        time.sleep(5)
        self.driver.find_elements(By.ID, "cover")[0].click()
        return self._wait_for_download_url()

    def __get_url_123series(self, url) -> None:
        try:
            self.driver.get(url)
        except TimeoutException:
            # The useful page and player normally exist by this point; stop the
            # ad/analytics requests that kept the load event open.
            try:
                self.driver.execute_script("window.stop();")
            except Exception:
                pass

        try:
            WebDriverWait(self.driver, 15).until(
                lambda driver: driver.find_elements(By.ID, "main-wrapper")
            )
        except TimeoutException as exc:
            raise DownloadLinkDoesNotExist(
                f"{url} has no presentation of video :/"
            ) from exc

    def __get_embedded_stream_123series(
        self, player_url: Optional[str] = None, timeout: int = 30
    ) -> seleniumwire.request.Request:
        """Resolve the stream URL prepared by the site's embedded player.

        The player no longer requests its HLS playlist until the user presses
        play, so waiting for browser traffic alone always times out in headless
        Chrome. The playlist is still present in the player HTML.
        """

        def iframe_url(driver):
            frames = driver.find_elements(By.ID, "iframe-player")
            return frames[0].get_attribute("src") if frames else False

        if player_url is None:
            player_url = WebDriverWait(self.driver, timeout).until(iframe_url)
        user_agent = self.driver.execute_script("return navigator.userAgent")
        page_url = self.driver.current_url
        browser_cookies = "; ".join(
            f"{cookie['name']}={cookie['value']}"
            for cookie in self.driver.get_cookies()
        )
        page_headers = {"Referer": page_url, "User-Agent": user_agent}
        if browser_cookies:
            page_headers["Cookie"] = browser_cookies

        last_error = None
        for attempt in range(3):
            try:
                response = requests.get(
                    player_url,
                    headers=page_headers,
                    timeout=(10, 30),
                )
                response.raise_for_status()
                break
            except requests.RequestException as exc:
                last_error = exc
                if attempt < 2:
                    time.sleep(1)
        else:
            assert last_error is not None
            raise last_error

        match = re.search(
            r"https?://[^\"'\\\s<>]+?\.m3u8[^\"'\\\s<>]*",
            response.text,
        )
        if not match:
            raise DidNotFindDownloadLink(
                f"Did not find a playlist in embedded player {response.url}"
            )

        stream_headers = [
            ("User-Agent", user_agent),
            ("Referer", response.url),
        ]
        player_cookies = "; ".join(
            f"{name}={value}" for name, value in response.cookies.items()
        )
        if player_cookies:
            stream_headers.append(("Cookie", player_cookies))

        return seleniumwire.request.Request(
            method="GET",
            url=html.unescape(match.group(0)),
            headers=stream_headers,
        )

    def _get_subtitles_123series(self, url) -> Optional[str]:
        return
        # TODO: implement (they removed it from the site, it is inside the videos :/)
        self.__get_url_123series(url)
        time.sleep(5)  # need the subtitles to load properly...
        subtitles_dropdown = self.driver.find_elements(By.ID, "subtitles-dropdown")[0]
        for subtitles in subtitles_dropdown.children():  # type: ignore
            if SUBTITLE_LANGUAGE.lower() in subtitles.text.lower():
                print(f"found subtitles link in {url}")
                return subtitles.get_property("value")

    def __try_all_servers_123series(self, url) -> seleniumwire.request.Request:
        try:
            servers = WebDriverWait(self.driver, 20).until(
                lambda driver: driver.find_elements(By.CSS_SELECTOR, "#list_of .sv-item")
                or False
            )
        except TimeoutException as exc:
            raise DidNotFindDownloadLink(f"No servers were listed for {url}") from exc

        errors = []
        for server in servers:
            player_url = server.get_attribute("data-id")
            if not player_url:
                continue
            try:
                return self.__get_embedded_stream_123series(
                    player_url=player_url,
                    timeout=10,
                )
            except (DidNotFindDownloadLink, requests.RequestException) as exc:
                errors.append(str(exc))

        details = f" Last error: {errors[-1]}" if errors else ""
        raise DidNotFindDownloadLink(
            f"All listed servers for {url} failed.{details}"
        )

    def _get_download_link_123series(self, url) -> seleniumwire.request.Request:
        self.__get_url_123series(url)
        try:
            return self.__get_embedded_stream_123series()
        except (
            DidNotFindDownloadLink,
            requests.RequestException,
            TimeoutException,
        ) as exc:
            print(
                f"Error resolving the default player for {url}: {exc}. "
                "Checking other servers."
            )
        return self.__try_all_servers_123series(url)
