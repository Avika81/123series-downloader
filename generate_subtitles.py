from pathlib import Path
import whisper
import ctypes


MODEL = whisper.load_model("large-v3-turbo", device="cuda")




def generate_subtitles(video_path):
    video_path = str(video_path)
    output_path = video_path.replace(".mp4", ".srt")
    if Path(output_path).exists():
        return

    print(f"Generating subtitles for {video_path}")
    # Transcribe video
    result = MODEL.transcribe(video_path)

    # Write SRT file
    def format_timestamp(seconds):
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        ms = int((seconds - int(seconds)) * 1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"

    with open(output_path, "w", encoding="utf-8") as f:
        for i, seg in enumerate(result["segments"], start=1):
            start = format_timestamp(seg["start"])  # type: ignore
            end = format_timestamp(seg["end"])  # type: ignore
            text = seg["text"].strip()  # type: ignore

            f.write(f"{i}\n")
            f.write(f"{start} --> {end}\n")
            f.write(f"{text}\n\n")

    print(f"Subtitles saved to: {output_path}")


if __name__ == "__main__":
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000002)

    # for path in (Path(__file__).parent).rglob("*.mp4"):
    for path in Path(r"C:\checkouts\123series-downloader\series\game of thrones").rglob(
        "*.mp4"
    ):
        generate_subtitles(path)
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
