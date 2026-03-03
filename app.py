import os
import sys
import json
import socket
import datetime
import subprocess
from pathlib import Path
import rumps

CONFIG_FILE = "config.json"
DEFAULT_TITLE = "Local Podcast"
DEFAULT_PORT = 8000

class PodcastApp(rumps.App):
    def __init__(self):
        super(PodcastApp, self).__init__("Podcast: 🔴", quit_button=None)
        self.config = self.load_config()
        self.server_process = None
        self.log_file = None
        
        # UI Elements
        self.start_stop_button = rumps.MenuItem("Start Server", callback=self.toggle_server)
        dir_display = self.config.get('dir', 'Not Set')
        if len(dir_display) > 20:
            dir_display = f"...{dir_display[-17:]}"
        self.dir_button = rumps.MenuItem(f"Directory: {dir_display}", callback=self.select_directory)
        self.name_button = rumps.MenuItem(f"Name: {self.config.get('title', DEFAULT_TITLE)}", callback=self.set_name)
        self.port_button = rumps.MenuItem(f"Port: {self.config.get('port', DEFAULT_PORT)}", callback=self.set_port)
        self.copy_link_button = rumps.MenuItem("Copy RSS Link", callback=self.copy_link)
        self.quit_button_custom = rumps.MenuItem("Quit", callback=self.quit_app)
        
        self.menu = [
            self.start_stop_button,
            "---",
            self.dir_button,
            self.name_button,
            self.port_button,
            "---",
            self.copy_link_button,
            "---",
            self.quit_button_custom
        ]

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    return json.load(f)
            except Exception as e:
                print(f"Error loading config: {e}")
        return {"dir": "", "title": DEFAULT_TITLE, "port": DEFAULT_PORT}

    def save_config(self):
        with open(CONFIG_FILE, "w") as f:
            json.dump(self.config, f)

    def select_directory(self, _):
        script = 'POSIX path of (choose folder with prompt "Select Podcast Directory")'
        try:
            result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=True)
            selected_dir = result.stdout.strip()
            if selected_dir:
                self.config['dir'] = selected_dir
                self.save_config()
                display_dir = f"...{selected_dir[-17:]}" if len(selected_dir) > 20 else selected_dir
                self.dir_button.title = f"Directory: {display_dir}"
                rumps.notification("Podcast App", "Directory updated", selected_dir)
        except subprocess.CalledProcessError:
            pass

    def set_name(self, _):
        current_title = self.config.get('title', DEFAULT_TITLE)
        response = rumps.Window(
            message="Enter Podcast Name:",
            title="Podcast App",
            default_text=current_title,
            dimensions=(300, 20)
        ).run()
        
        if response.clicked:
            new_title = response.text.strip()
            if new_title:
                self.config['title'] = new_title
                self.save_config()
                self.name_button.title = f"Name: {new_title}"
                if self.server_process:
                    rumps.notification("Podcast App", "Name updated", f"New name '{new_title}' will apply on next restart.")
                else:
                    rumps.notification("Podcast App", "Name updated", new_title)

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
                    self.port_button.title = f"Port: {new_port}"
                    if self.server_process:
                        rumps.notification("Podcast App", "Port updated", f"Port '{new_port}' will apply on next restart.")
                    else:
                        rumps.notification("Podcast App", "Port updated", str(new_port))
                else:
                    rumps.alert("Error", "Port must be between 1024 and 65535.")
            else:
                rumps.alert("Error", "Port must be a valid number.")

    def toggle_server(self, _):
        # Determine the base directory where this script resides (handling bundle)
        if getattr(sys, 'frozen', False):
            # Running in a bundle (.app)
            # Resources folder in the bundle
            script_dir = os.path.join(os.path.dirname(os.path.dirname(sys.executable)), "Resources")
            # If Resources doesn't exist, fallback to base
            if not os.path.exists(script_dir):
                 script_dir = os.path.dirname(os.path.abspath(__file__))
        else:
            script_dir = os.path.dirname(os.path.abspath(__file__))

        server_script = os.path.join(script_dir, "server.py")
        log_path = os.path.join(script_dir, "server.log")

        if self.server_process is None:
            port = self.config.get('port', DEFAULT_PORT)
            # Check if port is already in use
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                if s.connect_ex(('127.0.0.1', port)) == 0:
                    rumps.alert("Error", f"Port {port} is already in use. Please check if another instance of the server is running or change the port.")
                    return

            if not self.config.get('dir'):
                rumps.alert("Error", "Please select a directory first.")
                return
            if not os.path.exists(server_script):
                rumps.alert("Error", f"Could not find server.py at: {server_script}")
                return

            env = os.environ.copy()
            env["PODCAST_DIR"] = self.config.get('dir')
            env["PODCAST_TITLE"] = self.config.get('title', DEFAULT_TITLE)
            env["PORT"] = str(port)
            env["PYTHONPATH"] = script_dir
            
            try:
                self.log_file = open(log_path, "a")
                self.log_file.write(f"\n--- SESSION START: {datetime.datetime.now()} ---\n")
                self.log_file.write(f"Script: {server_script}\n")
                self.log_file.flush()
                
                # Use absolute path to python if possible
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
                rumps.notification("Podcast App", "Server Started", "The podcast server is now running.")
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

    def copy_link(self, _):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(('10.255.255.255', 1))
            IP = s.getsockname()[0]
        except Exception:
            IP = '127.0.0.1'
        finally:
            s.close()
            
        port = self.config.get('port', DEFAULT_PORT)
        url = f"http://{IP}:{port}/feed.xml"
        subprocess.run(['pbcopy'], input=url.encode('utf-8'))
        rumps.notification("Podcast App", "Copied to Clipboard", url)

    def quit_app(self, _):
        if self.server_process is not None:
            self.server_process.terminate()
            self.server_process.wait()
        rumps.quit_application()

if __name__ == "__main__":
    PodcastApp().run()
