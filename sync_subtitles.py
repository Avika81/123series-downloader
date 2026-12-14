from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import ffsubsync
import importlib.util
import os
import glob

from persist_cache.persist_cache import cache
import logging
from contextlib import contextmanager

import pysubs2

# MODEL = whisper.load_model("large-v3-turbo")


# webrtcvad is ffsubsync's default speech detector, but it has no wheels for
# Python 3.15 on Windows. Fall back to auditok, which is pure Python.
VAD = (
    "subs_then_webrtc"
    if importlib.util.find_spec("webrtcvad")
    else "subs_then_auditok"
)

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


@contextmanager
def suppress_info_logs(logger=None):
    logger = logger or logging.getLogger()

    old_level = logger.level
    logger.setLevel(logging.WARNING)  # Ignore INFO and DEBUG

    try:
        yield
    finally:
        logger.setLevel(old_level)


SYNC_EXECUTOR = ThreadPoolExecutor(max_workers=16)


def sync_all_series():
    for base_path in glob.glob(str(Path(__file__).parent / "series" / "*" / "*")):
        sync_all_movies(base_path=base_path)
    SYNC_EXECUTOR.shutdown(wait=True)


def sync_one(subtitles_path, video_path):
    try:
        _sync_subtitles(
            video_path=video_path,
            subtitles_path=subtitles_path,
        )
    except ValueError as e:
        if (
            e.args[0]
            == "Unable to detect speech. Perhaps try specifying a different stream / track, or a different vad."
        ):
            print(f"Error with video {video_path}. Removing it.")
            os.remove(video_path)
        else:
            raise


def sync_all_movies(
    base_path=str(Path(__file__).parent / "movies"), shutdown_executor=False
):
    files = os.listdir(base_path)
    for video_file in files:
        if video_file.endswith(".mp4"):
            subtitles_file = video_file.replace(".mp4", ".vtt")
            video_path = os.path.join(base_path, video_file)
            subtitles_path = os.path.join(base_path, subtitles_file)
            if subtitles_file in files:
                sync_one(subtitles_path=subtitles_path, video_path=video_path)
                # SYNC_EXECUTOR.submit(
                #     lambda: sync_one(
                #         subtitles_path=subtitles_path, video_path=video_path
                #     )
                # )
    if shutdown_executor:
        print("Your subtitle are synchronized and perfect (I hope) :)")
        # SYNC_EXECUTOR.shutdown(wait=True)


@cache
def _sync_subtitles(subtitles_path, video_path):
    print(f"Synchronizing: {subtitles_path}")
    args = ffsubsync.ffsubsync.make_parser().parse_args(
        args=[
            "-i",
            subtitles_path,
            "--overwrite-input",
            video_path,
            "--log-dir-path",
            ".ffsubsync",
            "--vad",
            VAD,
        ]
    )
    with suppress_info_logs():
        resp = ffsubsync.ffsubsync.run(
            args,
        )
    if not resp["sync_was_successful"]:
        raise RuntimeError()
    # if abs(resp["offset_seconds"]) > 1:
    #     print(f"Rerunning, previous resp: {resp}")
    #     return _sync_subtitles(subtitles_path, video_path)

    print(resp)
    return resp


if __name__ == "__main__":
    sync_all_movies()
    sync_all_series()
    print("Done, your subtitle are synchronized and perfect (I hope) :)")
