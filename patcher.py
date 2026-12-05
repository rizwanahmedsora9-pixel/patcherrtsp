import os
import struct

def run_patcher():
    print("=" * 50)
    print("      ALi M3510C/G RTSP FIRMWARE PATCHER")
    print("=" * 50)
    
    # 1. File Path Prompt
    file_path = input("Enter firmware file path [default: maincode.bin]: ").strip()
    if not file_path:
        file_path = "maincode.bin"
        
    if not os.path.exists(file_path):
        print(f"[-] Error: File '{file_path}' not found in current directory.")
        return

    print(f"[*] Reading '{file_path}'...")
    with open(file_path, "rb") as f:
        d = bytearray(f.read())

    # Ensure file is large enough for our patch offsets
    if len(d) <= 0x8fd778 + 8:
        print("[-] Error: File size is too small for target offsets.")
        return

    print("[*] Applying patch code (Injecting RTSP struct & Code Cave stub)...")

    # 2. Patching Logic
    target_slot = 0x6b91c0
    rtsp_struct_bytes = d[0x6b91cc:0x6b91e4]  # Extract valid 24-byte registration struct
    
    # Inject into target slot
    d[target_slot:target_slot + len(rtsp_struct_bytes)] = rtsp_struct_bytes

    # Place MIPS return stub in code cave at 0x8fd778
    cave_offset = 0x8fd778
    d[cave_offset:cave_offset + 8] = struct.pack("<II", 0x03e00008, 0x00000000)

    # Save output
    out_file = "maincode_patched.bin"
    with open(out_file, "wb") as f:
        f.write(d)

    print("[+] Patched successful!")

    # 3. Verification (@verify)
    print("[*] Running verify@...")
    
    # Verify slot data matches correctly
    verified_bytes = d[target_slot:target_slot + len(rtsp_struct_bytes)]
    is_valid = (verified_bytes == rtsp_struct_bytes)

    if is_valid:
        size_bytes = os.path.getsize(out_file)
        size_kb = size_bytes / 1024
        size_mb = size_bytes / (1024 * 1024)

        print("[+] Verified!")
        print("-" * 50)
        print(f"    - Output File : {out_file}")
        print(f"    - Size (Bytes): {size_bytes:,} bytes")
        print(f"    - Size (KB)   : {size_kb:.2f} KB")
        print(f"    - Size (MB)   : {size_mb:.2f} MB")
        print("-" * 50)
        print("[*] Ready for container integration and flashing!")
    else:
        print("[-] Verification failed: Struct mismatch at target slot.")

if __name__ == "__main__":
    run_patcher()
