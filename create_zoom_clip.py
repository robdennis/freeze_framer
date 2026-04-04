import argparse
import subprocess
import os
import shutil
import sys
import json


def check_dependencies():
    """Checks if all required command-line tools are installed."""
    for tool in ["yt-dlp", "ffmpeg", "ffprobe"]:
        if not shutil.which(tool):
            print(f"❌ Error: Required tool '{tool}' not found.")
            print("Please ensure FFmpeg (which includes ffprobe) and yt-dlp are installed and in your system's PATH.")
            sys.exit(1)


def run_command(command, description):
    """Runs a command and exits cleanly on failure."""
    print(f"▶️  {description}...")
    result = subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
        encoding='utf-8',
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    )
    print(f"✅ Success: {description} complete.")
    return result


def get_duration(file_path):
    """Gets the duration of a media file in seconds using ffprobe."""
    command = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", file_path
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        return float(result.stdout.strip())
    except (subprocess.CalledProcessError, ValueError):
        print(f"⚠️ Warning: Could not determine duration for {os.path.basename(file_path)}.")
        return None


def main():
    check_dependencies()
    parser = argparse.ArgumentParser(
        description="Download a YouTube clip and create a zoom/freeze-frame effect timed to an audio track."
    )
    parser.add_argument("url", type=str, help="The full URL of the YouTube video.")
    parser.add_argument("timestamp", type=float, help="Timestamp in seconds at which the freeze effect begins.")
    parser.add_argument("--zoom_duration", type=int, default=5,
                        help="Duration of the slow zoom in seconds (default: 5).")
    parser.add_argument("--clip_duration", type=float, default=5,
                        help="Duration of the pre-freeze video clip in seconds (default: 5).")
    parser.add_argument("--audio_track", type=str, help="Path to an MP3 audio file to play during the zoom.")
    parser.add_argument("-o", "--output", type=str, default="final_video.mp4",
                        help="Name of the final output video file (default: final_video.mp4).")
    parser.add_argument("--cookies", type=str, default=None,
                        help="Path to a cookies file for yt-dlp (e.g. cookies.txt).")

    parser.add_argument(
        "--clear-temp-files",
        action="store_true",
        help="If specified, clears the temp folder before processing begins."
    )
    # --- CHANGE #1: Added the new --keep-temp-files argument ---
    parser.add_argument(
        "--keep-temp-files",
        action="store_true",
        help="If specified, all temporary files will be kept for inspection after a successful run."
    )
    args = parser.parse_args()

    temp_dir = "temp_processing_files"
    if args.clear_temp_files and os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)
        print(f"🧹 Cleared existing temp files in '{temp_dir}'.")
    os.makedirs(temp_dir, exist_ok=True)

    raw_clip_path = os.path.abspath(os.path.join(temp_dir, "1_raw_clip.mp4"))
    base_clip_path = os.path.abspath(os.path.join(temp_dir, "1_base_clip.mp4"))
    last_frame_path = os.path.abspath(os.path.join(temp_dir, "2_last_frame.png"))
    zoom_video_path = os.path.abspath(os.path.join(temp_dir, "3_zoom_video_silent.mp4"))
    final_zoom_frame_path = os.path.abspath(os.path.join(temp_dir, "3b_final_zoom_frame.png"))
    static_hold_path = os.path.abspath(os.path.join(temp_dir, "4_static_hold_silent.mp4"))
    effect_video_silent_path = os.path.abspath(os.path.join(temp_dir, "5_effect_video_silent.mp4"))
    effect_video_with_audio_path = os.path.abspath(os.path.join(temp_dir, "6_effect_video_with_audio.mp4"))

    try:
        # Step 1: Download clip
        if os.path.exists(base_clip_path) and os.path.getsize(base_clip_path) > 0:
            if not args.keep_temp_files:  # Only show this if we are not debugging
                print(f"✅ Found existing clip in '{temp_dir}'. Skipping download.")
        else:
            start_time = max(0, args.timestamp - args.clip_duration)
            end_time = args.timestamp + 3  # extra buffer so keyframe rounding doesn't cut short
            yt_dlp_command = [
                "yt-dlp",
                "--download-sections", f"*{start_time}-{end_time}",
                "-f", "bestvideo+bestaudio/best",
                "--merge-output-format", "mp4",
                "-o", raw_clip_path,
                args.url
            ]
            if args.cookies:
                yt_dlp_command[1:1] = ["--cookies", args.cookies]
            run_command(yt_dlp_command, f"Downloading clip from {start_time}s to {end_time}s")
            run_command(
                ["ffmpeg", "-sseof", f"-{args.clip_duration}", "-i", raw_clip_path,
                 "-t", str(args.clip_duration), "-c:v", "libx264", "-c:a", "aac", "-y", base_clip_path],
                f"Trimming to precise {args.clip_duration}s ending at timestamp"
            )

        # Step 2: Create the silent zoom effect video
        run_command(["ffmpeg", "-sseof", "-0.1", "-i", base_clip_path, "-vframes", "1", "-y", last_frame_path],
                    "Extracting last frame")
        FPS = 25
        zoom_frames = args.zoom_duration * FPS
        zoom_filter = (
            f"zoompan=z='min(zoom+0.0015,1.5)':d={zoom_frames}:s=1920x1080:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'")
        run_command(
            ["ffmpeg", "-r", str(FPS), "-loop", "1", "-i", last_frame_path, "-vf", zoom_filter, "-c:v", "libx264", "-t",
             str(args.zoom_duration), "-pix_fmt", "yuv420p", "-y", zoom_video_path],
            f"Creating {args.zoom_duration}s zoom effect")

        effect_segments = [zoom_video_path]

        # Step 3: Create the static hold portion
        if args.audio_track:
            audio_duration = get_duration(args.audio_track)
            if audio_duration and audio_duration > args.zoom_duration:
                hold_duration = audio_duration - args.zoom_duration
                print(f"Audio is {audio_duration:.2f}s long. Adding a {hold_duration:.2f}s freeze-frame.")
                run_command(
                    ["ffmpeg", "-sseof", "-0.1", "-i", zoom_video_path, "-vframes", "1", "-y", final_zoom_frame_path],
                    "Extracting final zoomed frame")
                run_command(
                    ["ffmpeg", "-loop", "1", "-i", final_zoom_frame_path, "-c:v", "libx264", "-t", str(hold_duration),
                     "-pix_fmt", "yuv420p", "-r", str(FPS), "-y", static_hold_path], "Creating static hold video")
                effect_segments.append(static_hold_path)

        # Step 4: Combine effect segments
        effect_concat_list_path = os.path.join(temp_dir, "effect_concat_list.txt")
        with open(effect_concat_list_path, "w") as f:
            for segment in effect_segments:
                f.write(f"file '{segment.replace(os.sep, '/')}'\n")
        run_command(["ffmpeg", "-f", "concat", "-safe", "0", "-i", effect_concat_list_path, "-c", "copy", "-y",
                     effect_video_silent_path], "Combining silent effect segments")

        # Step 5: Add audio to effect segment
        effect_clip_for_final_join = effect_video_silent_path
        if args.audio_track:
            run_command(
                ["ffmpeg", "-i", effect_video_silent_path, "-i", args.audio_track, "-c:v", "copy", "-c:a", "aac",
                 "-map", "0:v", "-map", "1:a", "-y", effect_video_with_audio_path], "Adding audio to effect segment")
            effect_clip_for_final_join = effect_video_with_audio_path

        # Step 6: Final robust concatenation
        final_output_path = args.output
        if args.audio_track:
            final_output_path = os.path.join(os.path.dirname(os.path.abspath(args.audio_track)),
                                             os.path.basename(args.output))

        filter_complex = ("[0:v]scale=1920:1080[v0_scaled];[v0_scaled][0:a][1:v][1:a]concat=n=2:v=1:a=1[outv][outa]")
        final_render_command = ["ffmpeg", "-i", base_clip_path, "-i", effect_clip_for_final_join, "-filter_complex",
                                filter_complex, "-map", "[outv]", "-map", "[outa]", "-c:v", "libx264", "-c:a", "aac",
                                "-y", final_output_path]
        run_command(final_render_command, "Final robust concatenation with scaling")

        print(f"✅ Success! Final video saved as '{final_output_path}'")

    except subprocess.CalledProcessError as e:
        print("\n" + "=" * 60)
        print("❌ AN ERROR OCCURRED DURING PROCESSING")
        print(f"Command failed: {' '.join(e.cmd)}")
        print("--- STDERR ---")
        print(e.stderr)
        print("=" * 60)
        print(f"\nℹ️  Temporary files are kept for inspection in the folder:\n   {os.path.abspath(temp_dir)}")
        sys.exit(1)

    # --- CHANGE #2: Cleanup logic is now conditional based on the new flag ---
    if args.keep_temp_files:
        print(
            f"ℹ️  --keep-temp-files was specified. All temporary files have been kept for inspection in the folder:\n   {os.path.abspath(temp_dir)}")
    else:
        print("🧹 Cleaning up temporary files...")
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
        print("✨ Done!")


if __name__ == "__main__":
    main()