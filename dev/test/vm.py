"""What dev/test/vm.sh runs: answers the questions of the installers, and checks the result."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pexpect

work, repo = Path(sys.argv[1]), sys.argv[2]
start = time.monotonic()
# Only for the disk and users of this machine, which is deleted afterwards.
DISK, ROOT, USER = "disk-password", "root-password", "user-password"
failed = []


def say(text):
    print(f"[{time.monotonic() - start:5.0f}s] {text}", flush=True)


class Machine:
    def __init__(self, name, *options):
        kvm = os.access("/dev/kvm", os.W_OK)
        self.log = work / f"{name}.log"
        self.qemu = pexpect.spawn(
            "qemu-system-x86_64",
            [
                *("-machine", f"q35,accel={'kvm' if kvm else 'tcg'}", "-cpu", "host" if kvm else "max"),
                *("-smp", str(min(os.cpu_count(), 8)), "-m", "8G", "-display", "none", "-serial", "stdio"),
                *("-monitor", "none", "-no-reboot", "-nic", "user,model=virtio-net-pci"),
                *("-vga", "none", "-device", "virtio-gpu-pci"),
                *("-drive", f"if=pflash,format=raw,readonly=on,file={work}/code.fd"),
                *("-drive", f"if=pflash,format=raw,file={work}/vars.fd"),
                *("-drive", f"file={work}/disk.img,format=raw,if=virtio,cache=unsafe,discard=unmap"),
                *options,
            ],
            encoding="utf-8",
            codec_errors="replace",
            timeout=300,
        )
        self.qemu.logfile_read = self.log.open("w")

    def wait(self, pattern, timeout=300):
        self.qemu.expect(pattern, timeout=timeout)
        return self.qemu.match

    def answer(self, question, reply, timeout=300):
        self.wait(question, timeout)
        time.sleep(0.5)
        self.qemu.sendline(reply)

    def start(self, command):
        # In two parts, so that the echo of the command does not match.
        self.qemu.sendline(f'{command}; echo "@@"END"@@$?"')

    def end(self, timeout=300):
        code = int(self.wait(r"@@END@@(\d+)", timeout).group(1))
        return code, self.qemu.before

    def run(self, command, timeout=300):
        self.start(command)
        return self.end(timeout)

    def check(self, name, command, timeout=60):
        code, output = self.run(command, timeout)
        say(f"{'ok   ' if code == 0 else 'FAIL '} {name}")
        if code:
            failed.append(name)
            print("\n".join(output.splitlines()[1:][-25:]), flush=True)

    def login(self):
        self.answer("[Pp]assphrase", DISK)
        self.answer("testbox login:", "tester", 600)
        self.answer("Password:", USER)
        time.sleep(5)
        # The usual shell is fish, which draws its prompt with escape codes.
        self.qemu.sendline("exec bash --norc")
        self.wait(r"bash-[\d.]+\$ ")
        self.qemu.sendline("PS1='$ '; export PAGER=cat TERM=dumb; stty cols 200")

    def power_off(self, command="sudo poweroff"):
        self.qemu.sendline(command)
        self.wait(pexpect.EOF)


def install():
    uuid = subprocess.check_output(["blkid", "-s", "UUID", "-o", "value", work / "archlinux-x86_64.iso"], text=True)
    boot = work / "arch/boot/x86_64"
    vm = Machine(
        "install",
        *("-cdrom", str(work / "archlinux-x86_64.iso")),
        *("-kernel", str(boot / "vmlinuz-linux"), "-initrd", str(boot / "initramfs-linux.img")),
        *("-append", f"archisobasedir=arch archisosearchuuid={uuid.strip()} console=ttyS0,115200"),
        *("-virtfs", f"local,path={repo},mount_tag=repo,security_model=none,readonly=on"),
    )
    vm.answer("archiso login:", "root", 600)
    time.sleep(5)
    vm.qemu.sendline("exec bash --norc --noprofile")
    vm.wait(r"bash-[\d.]+# ")
    say("the ISO has started")
    vm.run("mkdir /m && mount -t 9p -o trans=virtio,ro repo /m && cp -R /m /root/dotfiles && cd /root/dotfiles")
    vm.check("the internet works", "for i in {1..20}; do (. ./lib.sh; online) && break; sleep 2; done; (. ./lib.sh; online)", 500)
    # pacstrap needs the keys of the packages, which the ISO prepares while it starts.
    vm.run("systemctl is-active --wait pacman-init.service; until [ -s /etc/pacman.d/gnupg/trustdb.gpg ]; do sleep 1; done")

    vm.start("SWAP_SIZE=2G ./0_live_install.sh")
    vm.answer("Disk to erase", "/dev/nothing")
    vm.answer("Disk to erase", "/dev/vda")
    vm.answer("Name of this computer", "testbox")
    vm.answer("User name", "tester")
    vm.answer("Swap size", "")
    vm.answer("Time zone", "")
    vm.answer("Type /dev/vda again", "/dev/vda")
    vm.answer("Enter passphrase", DISK)
    vm.answer("Verify passphrase", DISK)
    vm.answer("Enter passphrase for", DISK)
    vm.wait("Installing the base system")
    say("the disk is ready")
    vm.answer("New password:", ROOT, 2400)
    vm.answer("Retype new password:", "a typing mistake")
    vm.answer("New password:", ROOT)
    vm.answer("Retype new password:", ROOT)
    vm.answer("New password:", USER)
    vm.answer("Retype new password:", USER)
    vm.answer("Restart now", "")
    code, _ = vm.end()
    assert code == 0, "0_live_install.sh failed"
    say("ok    0_live_install.sh")

    # A restart would do this.
    vm.run("vgchange -an vg0; cryptsetup close luks")
    # With the rescue script, let the installed system talk to this script.
    vm.start("./9_iso_rescue.sh")
    vm.answer("Enter passphrase for", DISK)
    vm.wait(r"archiso /\]#")
    vm.qemu.sendline("sed -i 's/loglevel=3 quiet/console=tty0 console=ttyS0,115200/' /etc/default/grub")
    vm.qemu.sendline("grub-mkconfig -o /boot/grub/grub.cfg && echo GRUB''READY; exit")
    vm.wait("GRUBREADY")
    code, _ = vm.end()
    assert code == 0, "9_iso_rescue.sh failed"
    say("ok    9_iso_rescue.sh")
    vm.power_off("poweroff")


def desktop():
    vm = Machine("desktop")
    vm.login()
    say("ok    the installed system starts")
    # The last file wins, so this has to come after "wheel".
    vm.start("echo 'tester ALL=(ALL) NOPASSWD: ALL' | sudo tee /etc/sudoers.d/zz-test")
    vm.answer("password for tester", USER)
    vm.end()
    vm.check("sudo needs no password", "sudo -k; sudo -n true")
    vm.run("cd ~/Clone/Github/dotfiles")
    # One small package shows that paru works. The real ones take hours, and are not from Arch.
    vm.run("echo ntfsfixboot > packages-paru.lst")
    # Like a person who only presses Enter. The step "disk" asks for a password.
    vm.run("steps=$(sed -n 's/^STEPS=(\\(.*\\))$/\\1/p' 1_post_install.sh | sed 's/\\<disk\\>//')")
    vm.check("the steps are known", '[ -n "$steps" ]')
    vm.start("yes '' | ./1_post_install.sh $steps 2>&1 | tee ~/install.log | grep --line-buffered -aE '==>.*(Step|Done|stopped)'; (exit ${PIPESTATUS[1]})")
    step = ""
    while True:
        match = vm.wait([r"Step: (\w+)\s", r"@@END@@(\d+)"], 3000)
        if vm.qemu.match_index == 1:
            break
        step = match.group(1)
        say(f"step {step}")
    if match.group(1) != "0":
        say(f"FAIL  1_post_install.sh, in the step {step}")
        print(vm.run("tail -n 60 ~/install.log")[1], flush=True)
        sys.exit(1)
    vm.start("./1_post_install.sh disk")
    vm.answer("Enter passphrase", DISK)
    code, output = vm.end()
    if code:
        failed.append("disk")
        print(output, flush=True)
    say(f"{'FAIL ' if code else 'ok   '} 1_post_install.sh")
    vm.check("every package is installed", r"""bash -c '. ./lib.sh; pacman -Q paru $(packages packages-pacstrap.lst packages-pacman.lst) >/dev/null'""")
    vm.power_off()


def result():
    vm = Machine("result")
    vm.login()
    say("ok    it starts again")
    vm.run("cd ~/Clone/Github/dotfiles")
    vm.run("systemctl is-system-running --wait", 600)
    vm.check("nothing failed to start", "systemctl --failed --no-legend | tee /dev/stderr | (! grep -q .)")
    vm.check("the login screen runs", "systemctl is-active greetd && sleep 5 && pgrep -u greeter -a 'zgreeter|river|tuigreet'")
    vm.check("no drift", "dev/drift.sh | tee /dev/stderr | grep -q 'Everything is the same'")
    vm.check("ClamAV runs", "systemctl is-active clamav-daemon clamav-clamonacc clamav-freshclam clamav-scan.timer")
    # A harmless file that every scanner reports. In two parts, or they would report this script too.
    vm.run(r"""printf '%s%s' 'X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-' 'STANDARD-ANTIVIRUS-TEST-FILE!$H+H*' > ~/Downloads/virus""")
    vm.run("echo fine > ~/Downloads/file")
    # The scanner needs a while to load the list of viruses.
    vm.check("ClamAV blocks an infected file", "for i in {1..60}; do cat ~/Downloads/virus || break; sleep 2; done; ! cat ~/Downloads/virus", 200)
    vm.check("ClamAV lets other files open", "cat ~/Downloads/file")
    vm.power_off()


try:
    for part in (install, desktop, result):
        part()
except (pexpect.TIMEOUT, pexpect.EOF, AssertionError) as error:
    say(f"FAIL  {str(error).splitlines()[0]}")
    log = max(work.glob("*.log"), key=lambda path: path.stat().st_mtime)
    print("\n".join(log.read_text(errors="replace").splitlines()[-60:]), flush=True)
    sys.exit(1)
sys.exit(bool(failed))
