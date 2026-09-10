#!/usr/bin/env python3
"""SC2 Custom Campaign Manager - Ported and rewritted for Linux/Wine"""

import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
import zipfile
import shutil
import json
import os

from tkinterdnd2 import DND_FILES, TkinterDnD

# --- Helper functions ---
def parse_metadata(metadata_content):
    meta = {}
    for line in metadata_content.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            meta[key.strip()] = value.strip()
    return meta

def get_map_target(sc2_dir, campaign_name, map_name):
    base = sc2_dir / "Maps" / "Campaign"
    if campaign_name == "WoL":
        target = base / map_name
    elif campaign_name == "HotS":
        target = base / "swarm" / map_name
    elif campaign_name == "LotV":
        target = base / ("voidprologue" if "prologue" in map_name.lower() else "void") / map_name
    elif campaign_name == "NCO":
        target = base / "nova" / map_name
    else:
        target = base / map_name

    if target.exists() and not target.is_dir():
        target.unlink()
    target.mkdir(parents=True, exist_ok=True)
    return target

def get_mod_target(sc2_dir, mod_name):
    target = sc2_dir / "Mods" / mod_name
    if target.exists() and not target.is_dir():
        target.unlink()
    target.mkdir(parents=True, exist_ok=True)
    return target

def install_campaign(sc2_dir, zip_path, log_callback=None):
    sc2_dir = Path(sc2_dir)
    (sc2_dir / "Maps" / "Campaign").mkdir(parents=True, exist_ok=True)
    (sc2_dir / "Mods").mkdir(parents=True, exist_ok=True)

    home_dir = Path.home() / "sc2ccm"
    home_dir.mkdir(exist_ok=True)
    installed_file = home_dir / "sc2ccm_installed.json"

    if installed_file.exists():
        try:
            data = json.loads(installed_file.read_text())
            if not isinstance(data, dict):
                data = {"sc2_path": str(sc2_dir), "installed": []}
        except:
            data = {"sc2_path": str(sc2_dir), "installed": []}
        installed = data.get("installed", [])
    else:
        installed = []
        data = {"sc2_path": str(sc2_dir), "installed": installed}

    zip_path = Path(zip_path)
    if not zip_path.exists():
        if log_callback:
            log_callback(f"Zip file not found: {zip_path}\n")
        return installed

    with zipfile.ZipFile(zip_path, 'r') as z:
        metadata_file_in_zip = next((name for name in z.namelist() if name.endswith("metadata.txt")), None)
        if not metadata_file_in_zip:
            if log_callback:
                log_callback("metadata.txt not found in zip!\n")
            return installed

        metadata_content = z.read(metadata_file_in_zip).decode("utf-8")
        meta = parse_metadata(metadata_content)
        campaign = meta.get("campaign", "Unknown")
        title = meta.get("title", "Unknown")

        if log_callback:
            log_callback(f"Installing campaign: {title} ({campaign})\n")

        components = set()
        top_level_folder = Path(metadata_file_in_zip).parent
        for name in z.namelist():
            p = Path(name)
            if p.parts[0] == top_level_folder.name:
                top_component = p.parts[1] if len(p.parts) > 1 else None
                if top_component and (top_component.endswith(".SC2Map") or top_component.endswith(".SC2Mod")):
                    components.add(top_component)

        for comp in components:
            target_path = get_map_target(sc2_dir, campaign, comp) if comp.endswith(".SC2Map") else get_mod_target(sc2_dir, comp)
            if log_callback:
                log_callback(f"Installing component: {comp} -> {target_path}\n")

            for member in z.namelist():
                member_parts = Path(member).parts
                if len(member_parts) >= 2 and member_parts[0] == top_level_folder.name and member_parts[1] == comp:
                    relative_path = Path(*member_parts[2:])
                    dest = target_path / relative_path
                    if member.endswith("/"):
                        dest.mkdir(parents=True, exist_ok=True)
                    else:
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        with z.open(member) as source, open(dest, "wb") as f:
                            shutil.copyfileobj(source, f)

    entry = {"zip_name": zip_path.name, "title": title, "campaign": campaign, "components": list(components)}
    installed.append(entry)
    data["sc2_path"] = str(sc2_dir)
    data["installed"] = installed
    installed_file.write_text(json.dumps(data, indent=2))

    if log_callback:
        log_callback("Installation complete.\n")
    return installed

# --- Tkinter GUI ---
class CCMApp:
    def __init__(self, root):
        self.root = root
        self.root.title("SC2 Campaign Manager")
        self.root.geometry("950x650")
        self.root.minsize(800, 550)

        # Grid scaling
        for i in range(4):
            self.root.grid_columnconfigure(i, weight=1)
        self.root.grid_rowconfigure(2, weight=1)
        self.root.grid_rowconfigure(6, weight=1)
        self.root.grid_rowconfigure(9, weight=1)

        home_dir = Path.home() / "sc2ccm"
        home_dir.mkdir(exist_ok=True)
        self.installed_file = home_dir / "sc2ccm_installed.json"

        self.sc2_path = ""
        if self.installed_file.exists():
            try:
                data = json.loads(self.installed_file.read_text())
                if isinstance(data, dict):
                    self.sc2_path = data.get("sc2_path", "")
            except:
                pass

        # SC2 path
        tk.Label(root, text="StarCraft II Install Path:").grid(row=0, column=0, sticky="w")
        self.sc2_entry = tk.Entry(root, width=60)
        self.sc2_entry.grid(row=0, column=1, sticky="ew")
        self.sc2_entry.insert(0, self.sc2_path)
        tk.Button(root, text="Change SC2 Path", command=self.change_sc2_path).grid(row=0, column=2, sticky="w")

        # Drag & Drop + Browse
        tk.Label(root, text="Add Campaigns:").grid(row=1, column=0, columnspan=3, sticky="w")
        self.drop_area = tk.Listbox(root, width=100, height=10)
        self.drop_area.grid(row=2, column=0, columnspan=3, pady=5, sticky="nsew")
        self.drop_area.drop_target_register(DND_FILES)
        self.drop_area.dnd_bind('<<Drop>>', self.on_drop)

        scroll = tk.Scrollbar(root, orient=tk.VERTICAL, command=self.drop_area.yview)
        self.drop_area.config(yscrollcommand=scroll.set)
        scroll.grid(row=2, column=3, sticky="ns")

        tk.Button(root, text="Browse ZIPs", command=self.browse_files).grid(row=3, column=1, pady=5)

        # Installed campaigns 4-column
        tk.Label(root, text="Installed Campaigns:").grid(row=4, column=0, columnspan=4, sticky="w")
        self.listboxes = {}
        self.scrollbars = {}
        for i, camp in enumerate(["WoL", "HotS", "LotV", "NCO"]):
            tk.Label(root, text=camp).grid(row=5, column=i)
            lb_frame = tk.Frame(root)
            lb_frame.grid(row=6, column=i, sticky="nsew")
            lb_frame.grid_rowconfigure(0, weight=1)
            lb_frame.grid_columnconfigure(0, weight=1)
            lb = tk.Listbox(lb_frame, width=25, height=10)
            lb.grid(row=0, column=0, sticky="nsew")
            scroll = tk.Scrollbar(lb_frame, orient=tk.VERTICAL, command=lb.yview)
            scroll.grid(row=0, column=1, sticky="ns")
            lb.config(yscrollcommand=scroll.set)
            self.listboxes[camp] = lb
            lb.bind("<Delete>", lambda e, c=camp: self.delete_selected(c))
            tk.Button(root, text=f"Delete {camp}", command=lambda c=camp: self.delete_selected(c)).grid(row=7, column=i, pady=5)

        tk.Label(root, text="Status / Log:").grid(row=8, column=0, sticky="w")
        self.log_text = tk.Text(root, width=100, height=10)
        self.log_text.grid(row=9, column=0, columnspan=4, pady=5, sticky="nsew")

        log_scroll = tk.Scrollbar(root, orient=tk.VERTICAL, command=self.log_text.yview)
        self.log_text.config(yscrollcommand=log_scroll.set)
        log_scroll.grid(row=9, column=4, sticky="ns")

        self.load_installed()

    def change_sc2_path(self):
        path = filedialog.askdirectory()
        if path:
            self.sc2_path = path
            self.sc2_entry.delete(0, tk.END)
            self.sc2_entry.insert(0, path)
            self.update_json()

    def update_json(self):
        if self.installed_file.exists():
            try:
                data = json.loads(self.installed_file.read_text())
                if not isinstance(data, dict):
                    data = {"sc2_path": self.sc2_path, "installed": []}
            except:
                data = {"sc2_path": self.sc2_path, "installed": []}
        else:
            data = {"sc2_path": self.sc2_path, "installed": []}
        data["sc2_path"] = self.sc2_path
        if "installed" not in data:
            data["installed"] = []
        self.installed_file.write_text(json.dumps(data, indent=2))

    def log(self, message):
        self.log_text.insert(tk.END, message)
        self.log_text.see(tk.END)
        self.root.update()

    def on_drop(self, event):
        files = self.root.tk.splitlist(event.data)
        self.install_files(files)

    def browse_files(self):
        files = filedialog.askopenfilenames(filetypes=[("ZIP files", "*.zip")])
        self.install_files(files)

    def install_files(self, files):
        if not self.sc2_path:
            messagebox.showerror("Error", "Please define your StarCraft II path first!")
            return
        for f in files:
            if f.endswith(".zip"):
                self.log(f"Dropped file: {f}\n")
                try:
                    installed = install_campaign(self.sc2_path, f, log_callback=self.log)
                    self.refresh_listboxes(installed)
                except Exception as e:
                    messagebox.showerror("Error", str(e))

    def delete_selected(self, campaign_type):
        lb = self.listboxes[campaign_type]
        selection = lb.curselection()
        if not selection:
            return
        index = selection[0]
        title = lb.get(index)

        confirm = messagebox.askyesno(
            "Delete Campaign",
            f"Are you sure you want to delete '{title}'?\n"
            f"All files in the SC2 Maps/Mods directory for this campaign will be deleted."
        )
        if not confirm:
            return

        if self.installed_file.exists():
            data = json.loads(self.installed_file.read_text())
            installed = data.get("installed", [])
            to_delete = [entry for entry in installed if entry.get("title") == title and entry.get("campaign") == campaign_type]
            for entry in to_delete:
                for comp in entry.get("components", []):
                    try:
                        target_path = get_map_target(Path(self.sc2_path), campaign_type, comp) if comp.endswith(".SC2Map") else get_mod_target(Path(self.sc2_path), comp)
                        if target_path.exists():
                            shutil.rmtree(target_path)
                    except Exception as e:
                        self.log(f"Error deleting {comp}: {e}\n")
                installed.remove(entry)
            data["installed"] = installed
            self.installed_file.write_text(json.dumps(data, indent=2))

        lb.delete(index)

    def load_installed(self):
        if self.installed_file.exists():
            try:
                data = json.loads(self.installed_file.read_text())
                installed = data.get("installed", []) if isinstance(data, dict) else []
                self.refresh_listboxes(installed)
            except:
                pass

    def refresh_listboxes(self, installed):
        for lb in self.listboxes.values():
            lb.delete(0, tk.END)
        for camp_type in ["WoL", "HotS", "LotV", "NCO"]:
            lb = self.listboxes[camp_type]
            for entry in installed:
                if entry.get("campaign") == camp_type:
                    lb.insert(tk.END, entry.get("title", "Unknown"))

if __name__ == "__main__":
    root = TkinterDnD.Tk()
    app = CCMApp(root)
    root.mainloop()
