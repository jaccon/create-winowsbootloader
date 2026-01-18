import subprocess
import requests
from tqdm import tqdm
import os
import sys
import shutil
import time
import re
import plistlib

import argparse

# URL may expire; ideally, the user should have the file or download it manually
WIN11_ISO_URL = (
    "https://software.download.prss.microsoft.com/dbazure/"
    "Win11_23H2_English_x64v2.iso"
)

DEFAULT_ISO_NAME = "Windows11.iso"


def run(cmd, capture_output=True):
    if capture_output:
        return subprocess.check_output(cmd, shell=True, text=True)
    else:
        return subprocess.run(cmd, shell=True)


def list_usb_disks():
    print("🔍 Searching for USB devices...")
    try:
        output = subprocess.check_output("diskutil list -plist external", shell=True)
        data = plistlib.loads(output)
        disks = []
        
        # The plist contains a list in 'AllDisksAndPartitions'
        for disk in data.get('AllDisksAndPartitions', []):
            disk_id = "/dev/" + disk['DeviceIdentifier']
            size_bytes = disk.get('Size', 0)
            size_gb = f"{size_bytes / (1024**3):.1f} GB"
            
            # Try to find a reasonable volume name
            name = ""
            if 'Partitions' in disk:
                for part in disk['Partitions']:
                    vname = part.get('VolumeName', '')
                    if vname and vname not in ['EFI', 'Container']:
                        name = vname
                        break
            elif 'VolumeName' in disk:
                name = disk['VolumeName']

            disks.append({
                "id": disk_id,
                "size": size_gb,
                "name": name
            })
        return disks
    except Exception as e:
        print(f"⚠️ Error listing disks: {e}")
        return []


def elevate():
    """Restarts the current script with sudo if not root."""
    if os.geteuid() != 0:
        print("🔐 This script requires administrator permissions.")
        print("   Requesting sudo access...\n")
        try:
            # Maintain venv environment if applicable
            args = ["sudo", sys.executable] + sys.argv
            os.execvp("sudo", args)
        except Exception as e:
            print(f"❌ Failed to obtain permissions: {e}")
            sys.exit(1)


def check_dependencies():
    print("📦 Checking dependencies...")
    
    # 1. Check/Install Homebrew
    try:
        subprocess.check_output("which brew", shell=True)
    except subprocess.CalledProcessError:
        print("\n🍺 Homebrew not found!")
        print("💡 Homebrew is required to install system tools on macOS.")
        confirm = input("Would you like to install Homebrew now? (y/n): ")
        if confirm.lower() == 'y':
            print("⏳ Installing Homebrew (this may take a while)...")
            # Official Homebrew installation command
            install_cmd = '/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
            # Note: Installing brew as root is discouraged; we'll try to run as the original user.
            user = os.environ.get("SUDO_USER", os.environ.get("USER"))
            run(f'sudo -u {user} {install_cmd}', capture_output=False)
        else:
            print("❌ Aborted. The script cannot continue without Homebrew.")
            sys.exit(1)

    # 2. Check/Install wimlib
    try:
        subprocess.check_output("which wimlib-imagex", shell=True)
    except subprocess.CalledProcessError:
        print("\n✂️  wimlib not found! Installing via Homebrew...")
        user = os.environ.get("SUDO_USER", os.environ.get("USER"))
        # Run as the original user because brew dislikes running as root
        run(f"sudo -u {user} brew install wimlib", capture_output=False)
        
    print("✅ All dependencies are ready.\n")


def download_iso(target_path):
    # Look for any ISO in the folder if the default name doesn't exist
    if not os.path.exists(target_path):
        current_dir_isos = [f for f in os.listdir('.') if f.endswith('.iso')]
        if current_dir_isos:
            print(f"📂 Found local ISO: {current_dir_isos[0]}")
            return current_dir_isos[0]

    if os.path.exists(target_path):
        # Check if the file looks like a real ISO (over 1GB)
        if os.path.getsize(target_path) > 1024 * 1024 * 1024:
            print(f"✔ ISO already found: {target_path}")
            return target_path
        else:
            print(f"⚠️ File {target_path} found but seems invalid (too small).")

    print(f"⬇️  Downloading Windows 11 ISO ({WIN11_ISO_URL})...\n")
    print("Note: If the link fails, you will need to update the URL in the script.")

    try:
        response = requests.get(WIN11_ISO_URL, stream=True, timeout=10)
        response.raise_for_status()
        total = int(response.headers.get("content-length", 0))

        with open(target_path, "wb") as file, tqdm(
            desc="Download",
            total=total,
            unit="B",
            unit_scale=True,
            unit_divisor=1024,
        ) as bar:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    file.write(chunk)
                    bar.update(len(chunk))
        print("\n✔ Download complete\n")
        return target_path
    except Exception as e:
        print(f"❌ Download failed: {e}")
        print(f"Please point to a local ISO using --iso /path/to/file.iso")
        sys.exit(1)


def select_disk(disks):
    print("💽 Detected USB drives:\n")
    for i, d in enumerate(disks, 1):
        label = d['name'] if d['name'] else "Unnamed"
        print(f"  [{i}] {d['id']} - {d['size']} ({label})")

    if not disks:
        print("❌ No USB drives detected.")
        sys.exit(1)

    choice = input("\nSelect the drive number (or 'q' to quit): ")
    if choice.lower() == 'q':
        sys.exit(0)

    try:
        return disks[int(choice) - 1]["id"]
    except Exception:
        print("❌ Invalid selection")
        sys.exit(1)


def confirm_erase(disk):
    print("\n⚠️  CRITICAL WARNING ⚠️")
    print(f"All data on {disk} WILL BE ERASED.")
    print("This action is IRREVERSIBLE.\n")

    confirm = input(f"Confirm the disk ({disk}) by typing ERASE: ")

    if confirm != "ERASE":
        print("❌ Operation cancelled")
        sys.exit(0)


def prepare_disk(disk):
    print(f"\n🧹 Formatting {disk} as FAT32 (GPT)...")
    # Windows EFI installer requires GPT and FAT32 (MS-DOS)
    cmd = f"diskutil eraseDisk MS-DOS WIN11 GPT {disk}"
    subprocess.run(cmd, shell=True, check=True)
    print("✔ Drive formatted\n")


def mount_iso(iso_path):
    print(f"📂 Attempting to mount {iso_path}...")
    try:
        # Try to detach anything previously mounted to avoid conflicts
        subprocess.run(f"hdiutil detach \"{iso_path}\" 2>/dev/null", shell=True)
        
        output = run(f"hdiutil mount -readonly \"{iso_path}\"")
        mount_point = None
        for line in output.splitlines():
            if "/Volumes/" in line:
                parts = line.split("/Volumes/")
                mount_point = "/Volumes/" + parts[1].strip()
                break
        
        if mount_point and os.path.exists(mount_point):
             # Check if it's the Windows ISO
             if os.path.exists(os.path.join(mount_point, "setup.exe")):
                print(f"✔ ISO mounted at: {mount_point}")
                return mount_point

        # Fallback: search for recently mounted volumes that look like Windows
        print("🔍 Searching for mounted Windows volume...")
        for vol in os.listdir("/Volumes"):
            path = os.path.join("/Volumes", vol)
            if os.path.exists(os.path.join(path, "setup.exe")):
                print(f"✔ ISO located at: {path}")
                return path
                
    except Exception as e:
        print(f"❌ Error mounting ISO: {e}")
        sys.exit(1)
    return None


def copy_files(src, dest):
    print(f"\n🚀 Starting file copy to {dest}...")
    
    # Copy everything except install.wim
    sources_src = os.path.join(src, "sources")
    sources_dest = os.path.join(dest, "sources")
    
    if not os.path.exists(sources_dest):
        os.makedirs(sources_dest)

    # List of files to copy first (root)
    for item in os.listdir(src):
        if item.startswith('.'): continue # Ignore hidden files
        s = os.path.join(src, item)
        d = os.path.join(dest, item)
        
        if item == "sources":
            continue # Handle sources separately
            
        print(f"  Copying {item}...")
        if os.path.isdir(s):
            shutil.copytree(s, d, dirs_exist_ok=True)
        else:
            shutil.copy2(s, d)

    # Copy everything from sources except install.wim
    print("  Copying files from 'sources' (except install.wim)...")
    install_wim_path = None
    
    if os.path.exists(sources_src):
        for item in os.listdir(sources_src):
            if item.startswith('.'): continue
            s = os.path.join(sources_src, item)
            d = os.path.join(sources_dest, item)
            
            if item.lower() == "install.wim":
                install_wim_path = s
                continue
                
            if os.path.isdir(s):
                shutil.copytree(s, d, dirs_exist_ok=True)
            else:
                shutil.copy2(s, d)

    if install_wim_path:
        print("\n✂️  Splitting install.wim into 4GB parts for FAT32...")
        # Command: wimlib-imagex split <src> <dest_swm> <size_in_mb>
        swm_dest = os.path.join(sources_dest, "install.swm")
        cmd = f"wimlib-imagex split \"{install_wim_path}\" \"{swm_dest}\" 4000"
        subprocess.run(cmd, shell=True, check=True)
        print("✔ install.wim split and copied successfully")
    else:
        print("⚠️  Warning: install.wim not found in sources/")


BANNER = r"""
       ##################   ##################
       ##################   ##################
       ##################   ##################
       ##################   ##################
       ##################   ##################
       ##################   ##################
       ##################   ##################

       ##################   ##################
       ##################   ##################
       ##################   ##################
       ##################   ##################
       ##################   ##################
       ##################   ##################
       ##################   ##################

          PENDRIVER BOOTLOADER FOR WINDOWS
"""

def main():
    parser = argparse.ArgumentParser(description="Windows 11 USB Creator for macOS")
    parser.add_argument("--iso", help="Path to the local Windows ISO file")
    args = parser.parse_args()

    print(BANNER)
    print("\n" + "="*40)
    print("   PENDRIVER BOOTLOADER FOR WINDOWS")
    print("="*40 + "\n")

    # Dependency check is performed after sudo
    check_dependencies()
    
    iso_path = args.iso
    if iso_path:
        if not os.path.exists(iso_path):
            print(f"❌ Error: ISO not found at {iso_path}")
            sys.exit(1)
        print(f"📂 Using local ISO: {iso_path}")
    else:
        # If no flag was passed, look for Win11*.iso in the local folder
        iso_path = download_iso(DEFAULT_ISO_NAME)

    disks = list_usb_disks()
    if not disks:
        print("❌ No suitable USB drive found")
        sys.exit(1)

    disk = select_disk(disks)
    confirm_erase(disk)
    
    prepare_disk(disk)
    
    iso_mount = mount_iso(iso_path)
    if not iso_mount:
        print("❌ Failed to mount ISO. You may need to open the ISO manually once.")
        sys.exit(1)
        
    usb_mount = "/Volumes/WIN11"
    
    # Wait for the drive to mount after formatting
    print("⏳ Waiting for USB drive to mount...")
    for _ in range(15):
        if os.path.exists(usb_mount):
            break
        time.sleep(1)
    
    if not os.path.exists(usb_mount):
        print(f"❌ Error: {usb_mount} was not mounted")
        sys.exit(1)

    try:
        copy_files(iso_mount, usb_mount)
        print("\n✅ PROCESS COMPLETED SUCCESSFULLY!")
        print(f"Finish by ejecting the volumes in Finder.")
    except Exception as e:
        print(f"\n❌ An error occurred during the copy: {e}")
    finally:
        if iso_mount:
            print(f"\n⏏️  Detaching ISO ({iso_mount})...")
            subprocess.run(f"hdiutil detach \"{iso_mount}\" -force", shell=True)


if __name__ == "__main__":
    elevate()
    main()


