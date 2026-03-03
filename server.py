import os
import time
import socket
import signal
import datetime
import threading
import urllib.parse
import concurrent.futures
from pathlib import Path
from contextlib import asynccontextmanager
from typing import List, Dict, Any, Optional

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import Response
from mutagen.mp4 import MP4
from feedgen.feed import FeedGenerator

# --- CONFIGURATION ---
PODCAST_DIR = Path(os.environ.get("PODCAST_DIR", "./"))
PODCAST_TITLE = os.environ.get("PODCAST_TITLE", "Local Podcast")
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8000"))

# Global State
rss_feed_cache: str = ""
generation_status: str = "Idle"
processed_count: int = 0
total_count: int = 0
shutdown_event = threading.Event()

def get_local_ip() -> str:
    """Attempts to retrieve the local IP address of the machine."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        IP = s.getsockname()[0]
    except Exception:
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP

def parse_file_metadata(file_path: Path, base_url: str) -> Optional[Dict[str, Any]]:
    """Reads metadata for a single file. Designed to run in a thread pool."""
    if shutdown_event.is_set():
        return None
        
    try:
        audio = MP4(file_path)
        title = audio.tags.get('\xa9nam', [file_path.stem])[0]
        
        date_str = audio.tags.get('\xa9day', [''])[0]
        pub_date = None
        if date_str:
            try:
                 pub_date = datetime.datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                 if pub_date.tzinfo is None:
                     pub_date = pub_date.replace(tzinfo=datetime.timezone.utc)
            except Exception:
                pass
        
        if not pub_date:
            try:
                mtime = file_path.stat().st_mtime
                pub_date = datetime.datetime.fromtimestamp(mtime, tz=datetime.timezone.utc)
            except Exception:
                pub_date = datetime.datetime.now(datetime.timezone.utc)

        description = ""
        if 'desc' in audio.tags:
             description = audio.tags['desc'][0]
        elif '\xa9cmt' in audio.tags:
             description = audio.tags['\xa9cmt'][0]

        filename_quoted = urllib.parse.quote(file_path.name)
        file_url = f"{base_url}/audio/{filename_quoted}"
        
        return {
            'id': file_url,
            'title': title,
            'description': description,
            'pub_date': pub_date,
            'url': file_url,
            'length': str(file_path.stat().st_size)
        }
    except Exception as e:
        print(f"Error reading metadata for {file_path.name}: {e}", flush=True)
        return None

def generate_feed_background(base_url: str):
    """Background thread to handle the long-running scan concurrently."""
    global rss_feed_cache, generation_status, processed_count, total_count
    try:
        generation_status = "Scanning files..."
        files = sorted(list(PODCAST_DIR.glob("*.m4a")))
        total_count = len(files)
        
        if total_count == 0:
            generation_status = "Complete (No files)"
            return

        # Phase 1: Concurrently extract metadata (I/O heavy)
        metadata_results = []
        max_workers = min(32, (os.cpu_count() or 1) * 4) # Optimize for I/O bound tasks
        
        print(f"Starting parallel metadata extraction for {total_count} files using {max_workers} threads...", flush=True)
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Map files to futures
            future_to_file = {executor.submit(parse_file_metadata, fp, base_url): fp for fp in files}
            
            for i, future in enumerate(concurrent.futures.as_completed(future_to_file)):
                if shutdown_event.is_set():
                    print("Shutdown requested, aborting feed generation.", flush=True)
                    return
                    
                processed_count = i + 1
                if processed_count % 50 == 0 or processed_count == total_count:
                    print(f"[{processed_count}/{total_count}] Metadata extracted...", flush=True)
                
                result = future.result()
                if result:
                    metadata_results.append(result)

        # Phase 2: Build the feed sequentially (FeedGenerator is not thread-safe)
        generation_status = "Building RSS Feed..."
        print("Building RSS Feed XML...", flush=True)
        
        # Sort metadata by pub date (newest first is preferred for podcasts)
        metadata_results.sort(key=lambda x: x['pub_date'], reverse=True)
        
        fg = FeedGenerator()
        fg.load_extension('podcast')
        fg.title(PODCAST_TITLE)
        fg.description(f'Local archive of {PODCAST_TITLE} podcasts')
        fg.link(href=base_url, rel='alternate')
        fg.language('en')
        
        for meta in metadata_results:
            fe = fg.add_entry()
            fe.id(meta['id'])
            fe.title(meta['title'])
            fe.description(meta['description'])
            fe.pubDate(meta['pub_date'])
            fe.enclosure(meta['url'], meta['length'], 'audio/mp4')

        rss_feed_cache = fg.rss_str(pretty=True).decode('utf-8')
        generation_status = "Complete"
        print(f"Feed generation successfully finished! Ready for clients.", flush=True)
        
    except Exception as e:
        generation_status = f"Error: {e}"
        print(f"CRITICAL ERROR in background generation: {e}", flush=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    local_ip = get_local_ip()
    base_url = f"http://{local_ip}:{PORT}"
    
    print(f"--- SERVER STARTING ON {HOST}:{PORT} ---", flush=True)
    print(f"Local URL: {base_url}", flush=True)
    print(f"Feed URL:  {base_url}/feed.xml", flush=True)
    
    # Reset shutdown event
    shutdown_event.clear()
    
    # Start generation in background
    thread = threading.Thread(target=generate_feed_background, args=(base_url,))
    thread.daemon = True
    thread.start()
    
    if PODCAST_DIR.exists():
        app.mount("/audio", StaticFiles(directory=str(PODCAST_DIR)), name="audio")
        
    yield
    
    # Graceful shutdown handler
    print("Initiating graceful shutdown...", flush=True)
    shutdown_event.set()
    # Wait briefly for background threads to notice shutdown
    time.sleep(0.5)

app = FastAPI(lifespan=lifespan)

@app.get("/feed.xml")
async def get_feed():
    if rss_feed_cache:
        return Response(content=rss_feed_cache, media_type="application/xml")
    
    progress = f" ({processed_count}/{total_count})" if total_count > 0 else ""
    return Response(content=f"<?xml version='1.0' encoding='UTF-8'?><status>{generation_status}{progress}</status>", media_type="application/xml")

@app.get("/")
async def index():
    return {
        "title": PODCAST_TITLE,
        "status": generation_status,
        "processed": processed_count,
        "total": total_count,
        "directory": str(PODCAST_DIR),
        "port": PORT
    }

if __name__ == "__main__":
    # Ensure signal handlers allow clean exits in standalone mode
    signal.signal(signal.SIGINT, lambda s, f: sys.exit(0))
    signal.signal(signal.SIGTERM, lambda s, f: sys.exit(0))
    
    uvicorn.run(app, host=HOST, port=PORT, log_level="info", access_log=False)
