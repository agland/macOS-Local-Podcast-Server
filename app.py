import os
import sys
import json
import socket
import datetime
import subprocess
import string
import random
from pathlib import Path
import rumps

CONFIG_FILE = "config.json"
DEFAULT_PORT = 8000

def generate_id(title):
    valid_chars = f"-_{string.ascii_letters}{string.digits}"
    base_id = "".join(c for c in title.lower().replace(" ", "-") if c in valid_chars)
    if not base_id:
        return f"podcast-{random.randint(1000, 9999)}"
    return base_id

class PodcastApp(rumps.App):
    def __init__(self):
        super(PodcastApp, self).__init__("Podcast: 🔴", quit_button=None)
        self.config = self.load_config()
        self.server_process = None
        self.log_file = None
        self.build_menu()

    def build_menu(self):
        self.menu.clear()
        
        # Static elements at the top
        self.start_stop_button = rumps.MenuItem("Start Server", callback=self.toggle_server)
        if self.server_process:
            self.start_stop_button.title = "Stop Server"
            
        self.port_button = rumps.MenuItem(f"Port: {self.config.get('port', DEFAULT_PORT)}", callback=self.set_port)
        
        self.menu.add(self.start_stop_button)
        self.menu.add(self.port_button)
        self.menu.add(rumps.separator)
        
        # Dynamic Podcasts List
        podcasts = self.config.get('podcasts', [])
        
        for index, pod in enumerate(podcasts):
            pod_menu = rumps.MenuItem(f"🎧 {pod.get('title', 'Unknown')}")
            
            # Name Edit
            name_item = rumps.MenuItem(f"Rename: {pod.get('title')}")
            name_item.set_callback(self.create_callback_with_index(self.edit_podcast_name, index))
            
            # Directory Edit
            dir_display = pod.get('dir', 'Not Set')
            if len(dir_display) > 20:
                dir_display = f"...{dir_display[-17:]}"
            dir_item = rumps.MenuItem(f"Dir: {dir_display}")
            dir_item.set_callback(self.create_callback_with_index(self.edit_podcast_dir, index))
            
            # Copy Link
            copy_item = rumps.MenuItem("Copy RSS Link")
            copy_item.set_callback(self.create_callback_with_index(self.copy_podcast_link, index))
            
            # Remove
            remove_item = rumps.MenuItem("❌ Remove")
            remove_item.set_callback(self.create_callback_with_index(self.remove_podcast, index))
            
            pod_menu.add(name_item)
            pod_menu.add(dir_item)
            pod_menu.add(rumps.separator)
            pod_menu.add(copy_item)
            pod_menu.add(remove_item)
            
            self.menu.add(pod_menu)
        
        self.menu.add(rumps.separator)
        self.add_button = rumps.MenuItem("➕ Add New Podcast", callback=self.add_podcast)
        self.menu.add(self.add_button)
        self.menu.add(rumps.separator)
        self.menu.add(rumps.MenuItem("Quit", callback=self.quit_app))

    # Helper to pass the podcast index to callbacks
    def create_callback_with_index(self, func, index):
        def wrapper(sender):
            return func(index)
        return wrapper

    def load_config(self):
        default_config = {"port": DEFAULT_PORT, "podcasts": []}
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    cfg = json.load(f)
                    # Migrate old flat config if present
                    if 'dir' in cfg and 'title' in cfg:
                        return {
                            "port": cfg.get("port", DEFAULT_PORT),
                            "podcasts": [{
                                "id": generate_id(cfg["title"]),
                                "title": cfg["title"],
                                "dir": cfg["dir"]
                            }]
                        }
                    return cfg
            except Exception as e:
                print(f"Error loading config: {e}")
        return default_config

    def save_config(self):
        with open(CONFIG_FILE, "w") as f:
            json.dump(self.config, f, indent=2)
        self.build_menu()

    def add_podcast(self, _):
        response = rumps.Window(
            message="Enter Podcast Name:",
            title="New Podcast",
            default_text="My Awesome Podcast",
            dimensions=(300, 20)
        ).run()
        
        if response.clicked:
            title = response.text.strip()
            if not title:
                return
                
            script = 'POSIX path of (choose folder with prompt "Select Directory for: ' + title + '")'
            try:
                result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=True)
                selected_dir = result.stdout.strip()
                if selected_dir:
                    new_pod = {
                        "id": generate_id(title),
                        "title": title,
                        "dir": selected_dir
                    }
                    self.config.setdefault('podcasts', []).append(new_pod)
                    self.save_config()
                    rumps.notification("Podcast App", "Podcast Added", title)
            except subprocess.CalledProcessError:
                pass # User cancelled folder selection

    def edit_podcast_name(self, index):
        current_title = self.config['podcasts'][index]['title']
        response = rumps.Window(
            message="Edit Podcast Name:",
            title="Podcast App",
            default_text=current_title,
            dimensions=(300, 20)
        ).run()
        
        if response.clicked:
            new_title = response.text.strip()
            if new_title:
                self.config['podcasts'][index]['title'] = new_title
                # Could optionally update ID here, but probably safer to keep old ID so URLs don't break
                self.save_config()

    def edit_podcast_dir(self, index):
        title = self.config['podcasts'][index]['title']
        script = 'POSIX path of (choose folder with prompt "Select new directory for: ' + title + '")'
        try:
            result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=True)
            selected_dir = result.stdout.strip()
            if selected_dir:
                self.config['podcasts'][index]['dir'] = selected_dir
                self.save_config()
        except subprocess.CalledProcessError:
            pass
            
    def remove_podcast(self, index):
        title = self.config['podcasts'][index]['title']
        # Simple confirmation workaround for rumps
        response = rumps.Window(
            message=f"Type 'delete' to remove {title}:",
            title="Confirm Removal",
            default_text="",
            dimensions=(300, 20)
        ).run()
        
        if response.clicked and response.text.strip().lower() == 'delete':
            del self.config['podcasts'][index]
            self.save_config()
            rumps.notification("Podcast App", "Removed", title)

    def set_port(self, _):
        current_port = str(self.config.get('port', DEFAULT_PORT))
        response = rumps.Window(
            message="Enter Server Port (e.g. 8000):",
            title="Podcast App",
            default_text=current_port,
            dimensions=(300, 20)
        ).run()
        
        if response.clicked:
            new_port_str = response.text.strip()
            if new_port_str.isdigit():
                new_port = int(new_port_str)
                if 1024 <= new_port <= 65535:
                    self.config['port'] = new_port
                    self.save_config()
                    if self.server_process:
                        rumps.notification("Podcast App", "Port updated", f"Port '{new_port}' will apply on next restart.")
                else:
                    rumps.alert("Error", "Port must be between 1024 and 65535.")
            else:
                rumps.alert("Error", "Port must be a valid number.")

    def toggle_server(self, _):
        if getattr(sys, 'frozen', False):
            script_dir = os.path.join(os.path.dirname(os.path.dirname(sys.executable)), "Resources")
            if not os.path.exists(script_dir):
                 script_dir = os.path.dirname(os.path.abspath(__file__))
        else:
            script_dir = os.path.dirname(os.path.abspath(__file__))

        server_script = os.path.join(script_dir, "server.py")
        log_path = os.path.join(script_dir, "server.log")

        if self.server_process is None:
            port = self.config.get('port', DEFAULT_PORT)
            
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                if s.connect_ex(('127.0.0.1', port)) == 0:
                    rumps.alert("Error", f"Port {port} is already in use. Please check if another instance of the server is running or change the port.")
                    return

            podcasts = self.config.get('podcasts', [])
            if not podcasts:
                rumps.alert("Error", "Please add at least one podcast directory first.")
                return
                
            if not os.path.exists(server_script):
                rumps.alert("Error", f"Could not find server.py at: {server_script}")
                return

            env = os.environ.copy()
            env["PODCAST_CONFIG_JSON"] = json.dumps(podcasts)
            env["PORT"] = str(port)
            env["PYTHONPATH"] = script_dir
            
            try:
                self.log_file = open(log_path, "a")
                self.log_file.write(f"\n--- SESSION START: {datetime.datetime.now()} ---\n")
                self.log_file.flush()
                
                python_bin = sys.executable
                
                self.server_process = subprocess.Popen(
                    [python_bin, server_script],
                    env=env,
                    cwd=script_dir,
                    stdout=self.log_file,
                    stderr=subprocess.STDOUT
                )
                self.start_stop_button.title = "Stop Server"
                self.title = "Podcast: 🟢"
                rumps.notification("Podcast App", "Server Started", "Hosting multiple podcasts.")
            except Exception as e:
                rumps.alert("Error starting server", str(e))
        else:
            self.server_process.terminate()
            self.server_process.wait()
            self.server_process = None
            if self.log_file:
                self.log_file.close()
                self.log_file = None
            self.start_stop_button.title = "Start Server"
            self.title = "Podcast: 🔴"
            rumps.notification("Podcast App", "Server Stopped", "The podcast server has been stopped.")

    def copy_podcast_link(self, index):
        pod_id = self.config['podcasts'][index]['id']
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(('10.255.255.255', 1))
            IP = s.getsockname()[0]
        except Exception:
            IP = '127.0.0.1'
        finally:
            s.close()
            
        port = self.config.get('port', DEFAULT_PORT)
        url = f"http://{IP}:{port}/{pod_id}/feed.xml"
        subprocess.run(['pbcopy'], input=url.encode('utf-8'))
        rumps.notification("Podcast App", "Copied to Clipboard", f"Link for {self.config['podcasts'][index]['title']} copied.")

    def quit_app(self, _):
        if self.server_process is not None:
            self.server_process.terminate()
            self.server_process.wait()
        rumps.quit_application()

if __name__ == "__main__":
    PodcastApp().run()
