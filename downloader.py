import threading
import time
import requests
import yt_dlp
import queue
from concurrent.futures import ThreadPoolExecutor


def async_download_file_from_url(url, filename):
    return threading.Thread(
        target=download_file_from_url,
        args=(url, filename),
    ).start()


def download_file_from_url(url: str, filename: str):
    response = requests.get(url)
    with open(filename, "wb") as f:
        f.write(response.content)


def download(name: str, req):
    options = {
        "outtmpl": str(name),  # Output filename format
        "merge_output_format": "mp4",  # Merge video and audio into mp4
        "http_headers": req.headers,
        "hls_prefer_native": False,  # <-- CRITICAL
        "dash_prefer_native": True,
        "concurrent_fragment_downloads": 10,
        "quiet": True,
        "downloader": "ffmpeg",  # force ffmpeg
        "downloader_args": {
            "ffmpeg": [
                "-hls_flags",
                "delete_segments",
            ]
        },
        "hls_use_mpegts": True,
    }

    print(f"Downloading {name}")
    try:
        with yt_dlp.YoutubeDL(options) as ydl:  # type: ignore
            return ydl.download([req.url])
    except:
        print("Got an error with non-native, reverting to native")
        options["hls_prefer_native"] = True
        with yt_dlp.YoutubeDL(options) as ydl:  # type: ignore
            return ydl.download([req.url])


class DownloadVideos:
    def __init__(self, to_download=None, max_workers=16):
        self.to_download = to_download
        self.input_queue = queue.Queue()
        self.executor = ThreadPoolExecutor(max_workers=max_workers)
        self.futures = []
        self._queue_worker_thread = None
        self._start_queue_worker()

    def add(self, download_args: tuple):
        self.input_queue.put(download_args)

    # Function to continuously consume the queue and submit tasks to the executor
    def _start_queue_worker(self):
        self._queue_worker_thread = threading.Thread(target=self._queue_worker)
        self._queue_worker_thread.start()

    def _queue_worker(self):
        while True:
            args = self.input_queue.get()
            if args is None:  # Poison pill to shut down
                break
            # Pass the arguments to submit directly. A lambda here captured the
            # loop variable and could make several workers download the same
            # (last dequeued) episode.
            self.futures.append(self.executor.submit(download, *args))

    def wait_for_downloads(self):
        self.input_queue.put(None)
        self._queue_worker_thread.join()  # type: ignore
        self.executor.shutdown(wait=True)
        for future in self.futures:
            future.result()
        time.sleep(5)
