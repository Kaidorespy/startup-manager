"""Startup Manager - Easy view and manage Windows startup apps."""

import os
import sys
import json
import winreg
import subprocess
from pathlib import Path
from dataclasses import dataclass
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

# Startup folder path
STARTUP_FOLDER = Path(os.environ['APPDATA']) / 'Microsoft' / 'Windows' / 'Start Menu' / 'Programs' / 'Startup'

# Registry key for current user startup
REG_RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'

# Config for removed items history
CONFIG_DIR = Path(os.environ['APPDATA']) / 'StartupManager'
REMOVED_FILE = CONFIG_DIR / 'removed.json'
SETTINGS_FILE = CONFIG_DIR / 'settings.json'


def load_removed_items():
    """Load previously removed items."""
    if REMOVED_FILE.exists():
        try:
            with open(REMOVED_FILE, 'r') as f:
                return json.load(f)
        except:
            pass
    return []


def save_removed_items(items):
    """Save removed items list."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(REMOVED_FILE, 'w') as f:
        json.dump(items, f, indent=2)


def load_settings():
    """Load app settings."""
    if SETTINGS_FILE.exists():
        try:
            with open(SETTINGS_FILE, 'r') as f:
                return json.load(f)
        except:
            pass
    return {'auto_block': False}


def save_settings(settings):
    """Save app settings."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(SETTINGS_FILE, 'w') as f:
        json.dump(settings, f, indent=2)


@dataclass
class StartupItem:
    name: str
    path: str
    source: str  # 'folder' or 'registry'
    enabled: bool = True


# Patterns for "probably important" items
IMPORTANT_PATTERNS = {
    'security': [
        'norton', 'mcafee', 'kaspersky', 'avast', 'avg', 'bitdefender', 'malwarebytes',
        'defender', 'antivirus', 'firewall', 'security', 'protect', 'webroot', 'eset',
        'sophos', 'f-secure', 'trend micro', 'comodo', 'avira'
    ],
    'hardware': [
        'nvidia', 'geforce', 'radeon', 'amd ', 'realtek', 'intel', 'corsair', 'razer',
        'logitech', 'steelseries', 'hyperx', 'audio', 'sound', 'touchpad', 'synaptics',
        'wacom', 'tablet', 'graphics', 'display'
    ],
    'cloud': [
        'onedrive', 'dropbox', 'google drive', 'icloud', 'box sync', 'mega', 'sync',
        'cloud', 'adobe', 'creative cloud', 'backblaze', 'carbonite', 'spideroak'
    ]
}


def check_if_important(name, path):
    """Check if an item matches important patterns. Returns category or None."""
    search_text = (name + ' ' + path).lower()
    for category, patterns in IMPORTANT_PATTERNS.items():
        for pattern in patterns:
            if pattern in search_text:
                return category
    return None


def get_startup_items():
    """Get all startup items from folder and registry."""
    items = []

    # From startup folder
    if STARTUP_FOLDER.exists():
        for f in STARTUP_FOLDER.iterdir():
            if f.suffix.lower() in ('.lnk', '.exe', '.bat', '.cmd', '.vbs'):
                # For shortcuts, try to get target
                target = str(f)
                if f.suffix.lower() == '.lnk':
                    try:
                        import win32com.client
                        shell = win32com.client.Dispatch("WScript.Shell")
                        shortcut = shell.CreateShortCut(str(f))
                        target = shortcut.Targetpath or str(f)
                    except:
                        pass

                items.append(StartupItem(
                    name=f.stem,
                    path=target,
                    source='folder',
                    enabled=True
                ))

    # From registry (HKCU)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_READ) as key:
            i = 0
            while True:
                try:
                    name, value, _ = winreg.EnumValue(key, i)
                    items.append(StartupItem(
                        name=name,
                        path=value,
                        source='registry',
                        enabled=True
                    ))
                    i += 1
                except OSError:
                    break
    except:
        pass

    return items


def add_to_startup_folder(exe_path, name=None):
    """Add a shortcut to the startup folder."""
    exe_path = Path(exe_path)
    if not exe_path.exists():
        raise FileNotFoundError(f"File not found: {exe_path}")

    name = name or exe_path.stem
    shortcut_path = STARTUP_FOLDER / f"{name}.lnk"

    try:
        import win32com.client
        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(str(shortcut_path))
        shortcut.Targetpath = str(exe_path)
        shortcut.WorkingDirectory = str(exe_path.parent)
        shortcut.save()
        return True
    except Exception as e:
        print(f"Error creating shortcut: {e}")
        return False


def add_to_registry(exe_path, name=None):
    """Add to registry startup."""
    exe_path = Path(exe_path)
    name = name or exe_path.stem

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_WRITE) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, str(exe_path))
        return True
    except Exception as e:
        print(f"Error adding to registry: {e}")
        return False


def remove_from_startup_folder(name):
    """Remove from startup folder."""
    for ext in ['.lnk', '.exe', '.bat', '.cmd', '.vbs']:
        path = STARTUP_FOLDER / f"{name}{ext}"
        if path.exists():
            try:
                path.unlink()
                return True
            except:
                pass
    return False


def remove_from_registry(name):
    """Remove from registry startup."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_WRITE) as key:
            winreg.DeleteValue(key, name)
        return True
    except:
        return False


class StartupManager:
    def __init__(self):
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.root = ctk.CTk()
        self.root.title("Startup Manager")
        self.root.geometry("700x500")
        self.root.minsize(500, 300)

        self.removed_items = load_removed_items()
        self.removed_expanded = False
        self.settings = load_settings()

        self._create_ui()
        self._auto_block_check()
        self._initial_load()

    def _create_ui(self):
        # Header
        header = ctk.CTkFrame(self.root, fg_color='transparent')
        header.pack(fill='x', padx=20, pady=(20, 10))

        ctk.CTkLabel(header, text="Startup Apps", font=('Segoe UI', 20, 'bold')).pack(side='left')

        btn_frame = ctk.CTkFrame(header, fg_color='transparent')
        btn_frame.pack(side='right')

        ctk.CTkButton(btn_frame, text="+ Add", width=80, command=self._add_app).pack(side='left', padx=5)
        ctk.CTkButton(btn_frame, text="Refresh", width=80, fg_color='#333', hover_color='#444',
                      command=self._refresh_list).pack(side='left')

        # Scrollable list
        self.list_frame = ctk.CTkScrollableFrame(self.root)
        self.list_frame.pack(fill='both', expand=True, padx=20, pady=10)

        # Footer
        footer = ctk.CTkFrame(self.root, fg_color='transparent')
        footer.pack(fill='x', padx=20, pady=(0, 15))

        ctk.CTkButton(footer, text="Open Startup Folder", fg_color='transparent', border_width=1,
                      hover_color='#333', command=self._open_folder).pack(side='left')

        # Auto-block toggle
        self.auto_block_var = ctk.BooleanVar(value=self.settings.get('auto_block', False))
        self.auto_block_check = ctk.CTkCheckBox(
            footer,
            text="Auto-block removed items",
            variable=self.auto_block_var,
            command=self._toggle_auto_block,
            font=('Segoe UI', 10),
            checkbox_width=18,
            checkbox_height=18
        )
        self.auto_block_check.pack(side='left', padx=(20, 0))

        # Run at startup toggle
        self.run_at_startup_var = ctk.BooleanVar(value=self._check_run_at_startup())
        self.run_at_startup_check = ctk.CTkCheckBox(
            footer,
            text="Run at startup*",
            variable=self.run_at_startup_var,
            command=self._toggle_run_at_startup,
            font=('Segoe UI', 10),
            checkbox_width=18,
            checkbox_height=18
        )
        self.run_at_startup_check.pack(side='left', padx=(15, 0))

        # Tooltip-ish label
        tooltip = ctk.CTkLabel(footer, text="(?)", font=('Segoe UI', 9), text_color='#666',
                               cursor="hand2")
        tooltip.pack(side='left', padx=(2, 0))
        tooltip.bind("<Button-1>", lambda e: messagebox.showinfo(
            "Run at Startup",
            "When enabled, this app runs silently at startup, waits ~30 seconds "
            "for other apps to load, then removes any blocked items that snuck back in.\n\n"
            "This might not catch everything (some apps re-add themselves later), "
            "but it's a good first line of defense."
        ))

        # Second row of footer for experimental options
        footer2 = ctk.CTkFrame(self.root, fg_color='transparent')
        footer2.pack(fill='x', padx=20, pady=(0, 10))

        # Kill blocked processes toggle (experimental)
        self.kill_blocked_var = ctk.BooleanVar(value=self.settings.get('kill_blocked', False))
        self.kill_blocked_check = ctk.CTkCheckBox(
            footer2,
            text="Kill blocked processes",
            variable=self.kill_blocked_var,
            command=self._toggle_kill_blocked,
            font=('Segoe UI', 10),
            checkbox_width=18,
            checkbox_height=18,
            text_color='#aa6644'
        )
        self.kill_blocked_check.pack(side='left')

        # Warning tooltip
        kill_tooltip = ctk.CTkLabel(footer2, text="(experimental)", font=('Segoe UI', 9),
                                    text_color='#886644', cursor="hand2")
        kill_tooltip.pack(side='left', padx=(5, 0))
        kill_tooltip.bind("<Button-1>", lambda e: messagebox.showwarning(
            "Experimental Feature",
            "When enabled (with 'Run at startup'), this will KILL any running processes "
            "that match items in your removed list.\n\n"
            "USE WITH CAUTION:\n"
            "• Only affects apps YOU explicitly removed\n"
            "• Only runs at startup (not during normal use)\n"
            "• If something goes wrong, clear your removed history\n\n"
            "This is aggressive but effective against persistent apps like Edge."
        ))

        self.status = ctk.CTkLabel(footer, text="", font=('Segoe UI', 11), text_color='#888')
        self.status.pack(side='right')

    def _initial_load(self):
        """Load with a brief loading state, then auto-refresh to catch everything."""
        # Show loading
        self.status.configure(text="Loading...")
        loading_label = ctk.CTkLabel(self.list_frame, text="Loading startup items...",
                                      text_color='#888', font=('Segoe UI', 12))
        loading_label.pack(pady=40)
        self.root.update()

        # Do a silent first read (don't display yet)
        _ = get_startup_items()

        # After delay, do the real refresh that displays everything
        self.root.after(500, self._refresh_list)

    def _toggle_auto_block(self):
        """Toggle auto-block setting."""
        self.settings['auto_block'] = self.auto_block_var.get()
        save_settings(self.settings)

    def _toggle_kill_blocked(self):
        """Toggle kill blocked processes setting."""
        self.settings['kill_blocked'] = self.kill_blocked_var.get()
        save_settings(self.settings)
        if self.kill_blocked_var.get():
            self.status.configure(text="Kill blocked enabled - use with caution")

    def _check_run_at_startup(self):
        """Check if this app is set to run at startup."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_READ) as key:
                winreg.QueryValueEx(key, "StartupManager")
                return True
        except:
            return False

    def _toggle_run_at_startup(self):
        """Toggle run at startup setting."""
        if self.run_at_startup_var.get():
            # Add to startup with --silent flag
            exe_path = sys.executable
            if exe_path.endswith('python.exe') or exe_path.endswith('pythonw.exe'):
                # Running as script, use script path
                script_path = os.path.abspath(sys.argv[0])
                cmd = f'"{exe_path}" "{script_path}" --silent'
            else:
                # Running as frozen exe
                cmd = f'"{exe_path}" --silent'

            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_WRITE) as key:
                    winreg.SetValueEx(key, "StartupManager", 0, winreg.REG_SZ, cmd)
                self.status.configure(text="Added to startup")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to add to startup: {e}")
                self.run_at_startup_var.set(False)
        else:
            # Remove from startup
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_KEY, 0, winreg.KEY_WRITE) as key:
                    winreg.DeleteValue(key, "StartupManager")
                self.status.configure(text="Removed from startup")
            except:
                pass  # Already not there

    def _auto_block_check(self):
        """Check if any removed items have snuck back in, and remove them again."""
        if not self.settings.get('auto_block', False):
            return

        if not self.removed_items:
            return

        # Get current startup items
        current_items = get_startup_items()

        # Build set of removed item identifiers (by name, case-insensitive)
        removed_names = {r['name'].lower() for r in self.removed_items}

        blocked_count = 0
        for item in current_items:
            if item.name.lower() in removed_names:
                # This item was removed before but is back - remove it again
                if item.source == 'folder':
                    success = remove_from_startup_folder(item.name)
                else:
                    success = remove_from_registry(item.name)

                if success:
                    blocked_count += 1
                    print(f"Auto-blocked: {item.name}")

        if blocked_count > 0:
            # Show notification after UI is ready
            self.root.after(600, lambda: self._show_blocked_notification(blocked_count))

    def _show_blocked_notification(self, count):
        """Show notification about auto-blocked items."""
        item_word = "item" if count == 1 else "items"
        self.status.configure(text=f"Auto-blocked {count} {item_word} that snuck back in")

    def _refresh_list(self):
        # Clear existing
        for widget in self.list_frame.winfo_children():
            widget.destroy()

        items = get_startup_items()

        if not items:
            ctk.CTkLabel(self.list_frame, text="No startup items found",
                         text_color='#666', font=('Segoe UI', 12)).pack(pady=40)
        else:
            for item in sorted(items, key=lambda x: x.name.lower()):
                self._create_item_row(item)

        # Show removed items section if there are any
        if self.removed_items:
            self._create_removed_section()

        self.status.configure(text=f"{len(items)} items")

    def _create_removed_section(self):
        """Create the expandable removed items section."""
        # Separator
        sep = ctk.CTkFrame(self.list_frame, height=1, fg_color='#444')
        sep.pack(fill='x', pady=(20, 10))

        # Header (clickable to expand/collapse)
        header = ctk.CTkFrame(self.list_frame, fg_color='transparent')
        header.pack(fill='x')

        arrow = "▼" if self.removed_expanded else "▶"
        self.removed_header_btn = ctk.CTkButton(
            header,
            text=f"{arrow} Recently Removed ({len(self.removed_items)})",
            fg_color='transparent',
            hover_color='#333',
            text_color='#666',
            anchor='w',
            font=('Segoe UI', 11),
            command=self._toggle_removed
        )
        self.removed_header_btn.pack(side='left')

        # Clear history button
        ctk.CTkButton(
            header,
            text="Clear History",
            width=90,
            height=24,
            fg_color='transparent',
            hover_color='#333',
            text_color='#555',
            font=('Segoe UI', 10),
            command=self._clear_removed_history
        ).pack(side='right')

        # Removed items container (only show if expanded)
        if self.removed_expanded:
            self.removed_container = ctk.CTkFrame(self.list_frame, fg_color='transparent')
            self.removed_container.pack(fill='x', pady=(5, 0))

            for item in self.removed_items:
                self._create_removed_row(item)

    def _create_removed_row(self, item):
        """Create a row for a removed item."""
        row = ctk.CTkFrame(self.removed_container, fg_color='#1a1a1a', corner_radius=8)
        row.pack(fill='x', pady=2)

        # Info section
        info = ctk.CTkFrame(row, fg_color='transparent')
        info.pack(side='left', fill='x', expand=True, padx=15, pady=10)

        # Name (grayed out)
        name_frame = ctk.CTkFrame(info, fg_color='transparent')
        name_frame.pack(fill='x')

        ctk.CTkLabel(name_frame, text=item['name'], font=('Segoe UI', 12),
                     text_color='#555').pack(side='left')

        # Removed date
        removed_date = item.get('removed_at', '')
        if removed_date:
            ctk.CTkLabel(name_frame, text=f"removed {removed_date}",
                         font=('Segoe UI', 9), text_color='#444').pack(side='left', padx=(10, 0))

        # Path (truncated, grayed)
        path_display = item['path']
        if len(path_display) > 60:
            path_display = '...' + path_display[-57:]
        ctk.CTkLabel(info, text=path_display, font=('Segoe UI', 9),
                     text_color='#444', anchor='w').pack(fill='x')

        # Restore button
        ctk.CTkButton(row, text="Restore", width=70, height=26,
                      fg_color='#2d4a2d', hover_color='#3d6a3d',
                      font=('Segoe UI', 10),
                      command=lambda: self._restore_item(item)).pack(side='right', padx=15)

    def _toggle_removed(self):
        """Toggle removed section expanded/collapsed."""
        self.removed_expanded = not self.removed_expanded
        self._refresh_list()

    def _clear_removed_history(self):
        """Clear the removed items history."""
        if messagebox.askyesno("Clear History", "Clear all removed items history?"):
            self.removed_items = []
            save_removed_items(self.removed_items)
            self._refresh_list()

    def _restore_item(self, item):
        """Restore a removed item back to startup."""
        # Check if file still exists
        path = Path(item['path'])
        if not path.exists():
            messagebox.showerror("File Not Found", f"The file no longer exists:\n{item['path']}")
            return

        # Ask where to restore
        choice = messagebox.askquestion(
            "Restore Location",
            f"Restore '{item['name']}' to Startup Folder? (Yes)\n\nOr to Registry? (No)",
            icon='question'
        )

        if choice == 'yes':
            success = add_to_startup_folder(item['path'], item['name'])
        else:
            success = add_to_registry(item['path'], item['name'])

        if success:
            # Remove from removed list
            self.removed_items = [r for r in self.removed_items if r['path'] != item['path']]
            save_removed_items(self.removed_items)
            self.status.configure(text=f"Restored {item['name']}")
            self._refresh_list()
        else:
            messagebox.showerror("Error", f"Failed to restore {item['name']}")

    def _create_item_row(self, item):
        row = ctk.CTkFrame(self.list_frame, fg_color='#2a2a2a', corner_radius=8)
        row.pack(fill='x', pady=3)

        # Check if important
        importance = check_if_important(item.name, item.path)

        # Check if file exists
        file_exists = self._check_file_exists(item.path)

        # Info section
        info = ctk.CTkFrame(row, fg_color='transparent')
        info.pack(side='left', fill='x', expand=True, padx=15, pady=12)

        # Name
        name_frame = ctk.CTkFrame(info, fg_color='transparent')
        name_frame.pack(fill='x')

        name_color = '#ffffff' if file_exists else '#aa4444'
        ctk.CTkLabel(name_frame, text=item.name, font=('Segoe UI', 13, 'bold'),
                     text_color=name_color).pack(side='left')

        # File missing indicator
        if not file_exists:
            ctk.CTkLabel(name_frame, text="⚠ File missing",
                         font=('Segoe UI', 9), text_color='#aa4444').pack(side='left', padx=(10, 0))

        # Source badge
        badge_color = '#2d5a1d' if item.source == 'folder' else '#1d4a5a'
        badge_text = 'Folder' if item.source == 'folder' else 'Registry'
        badge = ctk.CTkLabel(name_frame, text=badge_text, font=('Segoe UI', 9),
                             fg_color=badge_color, corner_radius=4, padx=6, pady=1)
        badge.pack(side='left', padx=(10, 0))

        # Important indicator
        if importance and file_exists:
            indicator_config = {
                'security': ('⚠', '#aa6600', 'Security software'),
                'hardware': ('⚙', '#666699', 'Hardware utility'),
                'cloud': ('☁', '#4488aa', 'Cloud sync')
            }
            icon, color, tooltip = indicator_config.get(importance, ('•', '#888', ''))
            imp_label = ctk.CTkLabel(name_frame, text=f"{icon} {tooltip}",
                                     font=('Segoe UI', 9), text_color=color)
            imp_label.pack(side='left', padx=(10, 0))

        # Path (truncated)
        path_display = item.path
        if len(path_display) > 70:
            path_display = '...' + path_display[-67:]
        path_color = '#888' if file_exists else '#664444'
        ctk.CTkLabel(info, text=path_display, font=('Segoe UI', 10),
                     text_color=path_color, anchor='w').pack(fill='x')

        # Buttons frame
        btn_frame = ctk.CTkFrame(row, fg_color='transparent')
        btn_frame.pack(side='right', padx=15)

        # Open location button
        if file_exists:
            ctk.CTkButton(btn_frame, text="📁", width=32, height=28,
                          fg_color='#333', hover_color='#444',
                          font=('Segoe UI', 12),
                          command=lambda: self._open_location(item.path)).pack(side='left', padx=(0, 5))

        # Remove button
        ctk.CTkButton(btn_frame, text="Remove", width=70, height=28,
                      fg_color='#5a2a2a', hover_color='#7a3a3a',
                      font=('Segoe UI', 11),
                      command=lambda: self._remove_item(item)).pack(side='left')

    def _check_file_exists(self, path):
        """Check if the target file exists. Handles quoted paths and arguments."""
        # Strip quotes and any command-line arguments
        clean_path = path.strip('"').strip("'")
        # Try to get just the exe path (before any arguments)
        if ' ' in clean_path:
            # Could be "path with spaces" or path.exe -arguments
            # Check if the whole thing exists first
            if Path(clean_path).exists():
                return True
            # Try to find where the exe ends and args begin
            parts = clean_path.split()
            test_path = ""
            for part in parts:
                test_path = (test_path + " " + part).strip() if test_path else part
                if Path(test_path).exists():
                    return True
                # Also try with .exe extension
                if Path(test_path + ".exe").exists():
                    return True
            return False
        return Path(clean_path).exists()

    def _open_location(self, path):
        """Open file explorer to the file's location."""
        # Clean up the path
        clean_path = path.strip('"').strip("'")
        if ' ' in clean_path:
            parts = clean_path.split()
            test_path = ""
            for part in parts:
                test_path = (test_path + " " + part).strip() if test_path else part
                if Path(test_path).exists():
                    clean_path = test_path
                    break

        target = Path(clean_path)
        if target.exists():
            # Open explorer with the file selected
            subprocess.Popen(['explorer', '/select,', str(target)])

    def _add_app(self):
        filepath = filedialog.askopenfilename(
            title="Select Application or Script",
            filetypes=[
                ("Executables", "*.exe"),
                ("Batch files", "*.bat;*.cmd"),
                ("VBScript", "*.vbs"),
                ("PowerShell", "*.ps1"),
                ("Python", "*.py;*.pyw"),
                ("Shortcuts", "*.lnk"),
                ("All files", "*.*")
            ]
        )
        if not filepath:
            return

        # Ask for name
        dialog = ctk.CTkInputDialog(
            text="Name for startup entry:",
            title="Add to Startup"
        )
        name = dialog.get_input()

        if name is None:
            return
        if not name:
            name = Path(filepath).stem

        # Ask where to add
        choice = messagebox.askquestion(
            "Add Location",
            "Add to Startup Folder? (Yes)\n\nOr add to Registry? (No)",
            icon='question'
        )

        if choice == 'yes':
            if add_to_startup_folder(filepath, name):
                self.status.configure(text=f"Added {name} to startup folder")
            else:
                messagebox.showerror("Error", "Failed to add to startup folder")
        else:
            if add_to_registry(filepath, name):
                self.status.configure(text=f"Added {name} to registry")
            else:
                messagebox.showerror("Error", "Failed to add to registry")

        self._refresh_list()

    def _remove_item(self, item):
        confirm = messagebox.askyesno(
            "Remove Startup Item",
            f"Remove '{item.name}' from startup?\n\nSource: {item.source}"
        )
        if not confirm:
            return

        if item.source == 'folder':
            success = remove_from_startup_folder(item.name)
        else:
            success = remove_from_registry(item.name)

        if success:
            # Add to removed history
            removed_entry = {
                'name': item.name,
                'path': item.path,
                'source': item.source,
                'removed_at': datetime.now().strftime('%b %d')
            }
            # Avoid duplicates
            self.removed_items = [r for r in self.removed_items if r['path'] != item.path]
            self.removed_items.insert(0, removed_entry)
            # Keep only last 20
            self.removed_items = self.removed_items[:20]
            save_removed_items(self.removed_items)

            self.status.configure(text=f"Removed {item.name}")
        else:
            messagebox.showerror("Error", f"Failed to remove {item.name}")

        self._refresh_list()

    def _open_folder(self):
        subprocess.Popen(['explorer', str(STARTUP_FOLDER)])

    def run(self):
        self.root.mainloop()


def kill_blocked_processes(removed_items):
    """Kill any running processes that match removed items."""
    import psutil

    # Build list of exe names to look for (from paths)
    blocked_exes = set()
    for item in removed_items:
        path = item.get('path', '')
        # Extract exe name from path
        if path:
            # Clean up path - handle quotes and arguments
            clean_path = path.strip('"').strip("'")
            if '\\' in clean_path:
                exe_name = clean_path.split('\\')[-1].split()[0].lower()
            elif '/' in clean_path:
                exe_name = clean_path.split('/')[-1].split()[0].lower()
            else:
                exe_name = clean_path.split()[0].lower()

            if exe_name.endswith('.exe'):
                blocked_exes.add(exe_name)

    if not blocked_exes:
        return 0

    killed_count = 0
    for proc in psutil.process_iter(['name', 'pid']):
        try:
            proc_name = proc.info['name'].lower()
            if proc_name in blocked_exes:
                proc.kill()
                killed_count += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            pass

    return killed_count


def run_silent_check():
    """Run in silent mode - wait, check for removed items that came back, nuke them, exit."""
    import time

    settings = load_settings()

    # Wait for other startup apps to finish and potentially re-add themselves
    time.sleep(30)

    removed_items = load_removed_items()
    if not removed_items:
        sys.exit(0)

    # Get current startup items
    current_items = get_startup_items()

    # Build set of removed item identifiers (by name, case-insensitive)
    removed_names = {r['name'].lower() for r in removed_items}

    blocked_count = 0
    for item in current_items:
        if item.name.lower() in removed_names:
            if item.source == 'folder':
                success = remove_from_startup_folder(item.name)
            else:
                success = remove_from_registry(item.name)

            if success:
                blocked_count += 1

    # Kill blocked processes if enabled
    if settings.get('kill_blocked', False):
        kill_blocked_processes(removed_items)

    sys.exit(0)


if __name__ == "__main__":
    # Check for silent mode (run at startup)
    if '--silent' in sys.argv:
        run_silent_check()
    else:
        app = StartupManager()
        app.run()
