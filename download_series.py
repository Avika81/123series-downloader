from pathlib import Path
from selenium.common.exceptions import NoSuchWindowException

from downloader import DownloadVideos, async_download_file_from_url
from get_download_link import DownloadLinkDoesNotExist, GetDownloadLink
from my_series import *
from sync_subtitles import sync_all_series

URL_TEMPLATE = "https://123series.art/series/{name}/{season}-{episode}/"
# more than this and you should not watch this serie
MAX_EPISODE = 400
MAX_SEASON = 30
MAX_CONSECUTIVE_ERRORS = 3
# if True, sync all the subtitles once the downloads are done
SYNC_SUBTITLES_AT_END = False


class SerieDownloader:
    def __init__(self, serie):
        self.gvl = GetDownloadLink()
        self.dvs = DownloadVideos()
        self.serie = serie

    def get_filename(self, season, episode, extension="mp4"):
        name = (
            Path(__file__).parent
            / "series"
            / self.serie.human_name
            / f"{season:02}"
            / f"{season:02}-{episode:02}.{extension}"
        )
        if not name.parent.exists():
            name.parent.mkdir(parents=True)
        return name

    def get_episode_link(self, season, episode):
        return URL_TEMPLATE.format(name=self.serie.name, season=season, episode=episode)

    def download_subtitles(self, season, episode):
        name = self.get_filename(season=season, episode=episode, extension="vtt")
        if not name.exists():
            subtitles_link = self.gvl.get_subtitles_link(
                self.get_episode_link(season, episode)
            )
            if subtitles_link:
                async_download_file_from_url(subtitles_link, name)

    def download_episode(self, season, episode):
        name = self.get_filename(season=season, episode=episode)
        if name.exists():
            # No need to download twice
            return
        self.dvs.add(
            (
                name,
                self.gvl.get_download_link(self.get_episode_link(season, episode)),
            )
        )
        print(f"Added: {self.serie.human_name} - {season}:{episode}")

    def download_all(self):
        consecutive_errors = 0
        for season in range(1, MAX_SEASON):
            for episode in range(1, MAX_EPISODE):
                try:
                    self.download_subtitles(episode=episode, season=season)
                    self.download_episode(episode=episode, season=season)
                    consecutive_errors = 0
                except DownloadLinkDoesNotExist:
                    if episode == 1:
                        return self.exit()
                    break
                except NoSuchWindowException:
                    print("The browser window closed unexpectedly.")
                    return self.exit()
                except Exception as e:
                    consecutive_errors += 1
                    print(
                        f"Could not resolve {self.serie.human_name} - "
                        f"{season}:{episode}: {e}"
                    )
                    if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                        print(
                            f"Stopping {self.serie.human_name} after "
                            f"{consecutive_errors} consecutive errors."
                        )
                        return self.exit()
        return self.exit()

    def exit(self):
        try:
            self.dvs.wait_for_downloads()
        finally:
            self.gvl.close()


INCOMPLETE_SUFFIXES = {".part", ".ytdl", ".frag", ".temp", ".tmp"}


def cleanup_incomplete_downloads():
    series_root = Path(__file__).parent / "series"
    removed = 0
    for path in series_root.rglob("*"):
        if not path.is_file():
            continue
        suffixes = (
            path.suffixes
        )  # e.g. ['.mp4', '.part'] or ['.part', '-Frag1', '.part']
        if any(s in INCOMPLETE_SUFFIXES for s in suffixes):
            print(f"Removing incomplete: {path}")
            path.unlink()
            removed += 1
    print(f"Cleaned up {removed} incomplete download file(s).")


def main():
    cleanup_incomplete_downloads()
    for serie in SERIES:
        SerieDownloader(serie).download_all()
    if SYNC_SUBTITLES_AT_END:
        sync_all_series()


if __name__ == "__main__":
    main()
