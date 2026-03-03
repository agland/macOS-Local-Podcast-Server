# Local Podcast Server (macOS Menu Bar App)

A completely self-contained macOS Menu Bar application built in Python that hosts a local folder of `.m4a` files as an RSS feed. Perfect for listening to local audio archives via the Apple Podcasts app on iOS and macOS, without needing cloud hosting or an active internet connection!

## Features
- **Native macOS Interface**: Runs quietly in the status bar using `rumps`.
- **Zero Config Setup**: Uses native AppleScript dialogs to choose your podcast directory.
- **Lightning Fast Scanning**: Uses multi-threading (`concurrent.futures`) to instantly scan thousands of audio files to extract titles, descriptions, and dates.
- **Customizable**: Assign your own podcast series title and custom localhost port.
- **Copy & Paste Simplicity**: One-click "Copy RSS Link" straight to your macOS clipboard.
- **Graceful Execution**: The FastAPI server runs as an isolated background process to prevent any UI freezing or thread locking.

## Prerequisites
- macOS
- Python 3.9+
- The `ffmpeg` or `mutagen` tools installed for reading audio metadata (handled via `requirements.txt`).

## Installation for Development

1. **Clone this repository**:
   ```bash
   git clone https://github.com/yourusername/PodcastApp.git
   cd PodcastApp
   ```

2. **Install requirements**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the raw Python app**:
   ```bash
   python3 app.py
   ```

## Building the Standalone macOS App (`.app`)

If you want to create a portable `.app` bundle that you can put in your `/Applications` folder (or distribute to others):

1. **Install py2app**:
   ```bash
   pip install py2app
   ```

2. **Build the bundle**:
   ```bash
   python3 setup.py py2app
   ```
   *Note: Using `py2app -A` creates an Alias build for quick local testing. Run standard `py2app` for a fully self-contained distribution.*

3. Your standalone macOS application will be created in the `dist/` folder as `PodcastApp.app`.

## Usage
1. Click the 🔴 icon in your macOS status bar.
2. Select **Directory** to point the app to a folder containing `.m4a` audio files.
3. (Optional) Customize the **Name** and the networking **Port**.
4. Click **Start Server**. The icon will turn 🟢.
5. Click **Copy RSS Link** and paste it directly into your podcast player of choice (e.g., Apple Podcasts: *Library > Edit > Add a Show by URL...*).
