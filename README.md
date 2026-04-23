# Startup Manager

View and manage Windows startup programs.

![Status](https://img.shields.io/badge/status-85%25-yellow)
![Platform](https://img.shields.io/badge/platform-Windows-blue)
![License](https://img.shields.io/badge/license-MIT-green)

## What It Does

See everything that runs at startup. Disable or remove items with one click.

**Features:**
- Lists apps from both Registry and Startup folder
- Enable/disable startup items
- Remove items (with history for undo)
- Add new startup items
- Clean dark UI

## Installation

```bash
pip install customtkinter
python startup_manager.pyw
```

## Usage

1. Run the app
2. See all your startup programs
3. Toggle or remove the ones you don't want
4. Add new ones if needed

## Status

**~85% Complete**

It works. Interface is a bit clunky. Might have weird bugs when uninstalling stuff. The reason I don't use it is it's still hard to reach for (no hotkey, no system tray).

### What It Might Need
- [ ] System tray icon for easy access
- [ ] Global hotkey
- [ ] Better confirmation dialogs
- [ ] Smoother enable/disable UX

## Requirements

- Windows
- Python 3.8+
- `customtkinter`

## License

MIT
