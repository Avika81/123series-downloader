from pathlib import Path

from downloader import DownloadVideos, async_download_file_from_url
from get_download_link import GetDownloadLink
from my_series import MOVIES
from sync_subtitles import sync_all_movies

MOVIES_PATH = Path(__file__).parent / "movies"
# if True, sync all the subtitles once the downloads are done
SYNC_SUBTITLES_AT_END = False


def main():
    gvl = GetDownloadLink()
    dvs = DownloadVideos()
    for url in MOVIES:
        try:
            name = (
                str(
                    MOVIES_PATH / url.split("/movie")[1].split("/")[1].rsplit("-", 1)[0]
                )
                + ".mp4"
            )
            if not Path(name).exists():
                dvs.add((name, gvl.get_download_link(url)))

            subtitle_name = (
                str(
                    MOVIES_PATH / url.split("/movie")[1].split("/")[1].rsplit("-", 1)[0]
                )
                + ".vtt"
            )

            if not Path(subtitle_name).exists():
                subtitles_link = gvl.get_subtitles_link(url)
                if subtitles_link:
                    async_download_file_from_url(subtitles_link, subtitle_name)

        except Exception:
            print(f"Error downloading {url}")

    dvs.wait_for_downloads()
    import download_subtitles_subsource

    download_subtitles_subsource.download_missing_subtitles_for_movies()
    if SYNC_SUBTITLES_AT_END:
        sync_all_movies(shutdown_executor=True)


if __name__ == "__main__":
    main()
