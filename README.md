# Windows 11 USB Creator for macOS 

A Python script designed to create bootable Windows 11 USB drives directly on macOS, automatically handling the 4GB FAT32 limitation (using `install.wim` splitting).

## 🚀 Requirements

Before using, you need to have `wimlib` installed. It is required to split large Windows ISO files so they can fit on a FAT32-formatted USB drive.

### 1. Install wimlib via Homebrew
If you don't have Homebrew, install it first at [brew.sh](https://brew.sh).
```bash
brew install wimlib
```

### 2. Windows 11 ISO
Have a Windows 11 `.iso` file downloaded on your computer.

---

## 🛠 How to Use

The script must be run with `sudo` (it will request it automatically if not provided) to manage disks and partitions.

### Option A: Using a local ISO (Recommended)
Point directly to your ISO path:
```bash
python3 pendriveWin.py --iso /path/to/your/Windows11.iso
```

### Option B: Automatic Detection
If you run the command below, the script will look for any `.iso` file in the current folder, or try to download the default one (note: Microsoft links expire quickly):
```bash
python3 pendriveWin.py
```

---

## 📖 Operation Flow

1. **Verification**: The script checks if `wimlib` and Homebrew are installed (and offers to install them if missing).
2. **Disk Selection**: Lists all detected external USB devices.
3. **Confirmation**: Displays a critical warning and asks you to type `ERASE` to confirm formatting the selected drive.
4. **Preparation**: Formats the drive as **GPT** with a **FAT32** partition (required for UEFI boot).
5. **Copy and Split**: 
   - Copies all files from the ISO.
   - Detects if `install.wim` is larger than 4GB.
   - Splits it into smaller `.swm` files to ensure FAT32 compatibility.
6. **Finalization**: Detaches the ISO and the USB drive is ready for use.

---

## ⚠️ Important Warnings

- **Backup**: All data on the selected USB drive will be permanently erased.
- **Format**: The drive will be created in UEFI mode, compatible with most modern PCs.
- **Sudo**: Root access is required for commands like `diskutil eraseDisk`.

---

## 🧪 Development

This project uses:
- `argparse` for the command-line interface.
- `plistlib` for accurate macOS device reading.
- `subprocess` for system tool interaction.
- `tqdm` for the download progress bar.
