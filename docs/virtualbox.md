# `vm` labs in VirtualBox, without nested virtualization

**Audience:** the learner who plays dsoxlab inside a VirtualBox virtual machine
where nested virtualization is off or impossible: a Windows where Hyper-V, WSL2,
the Virtual Machine Platform or Memory Integrity holds VT-x/AMD-V, a CPU that
does not expose it, or a policy that forbids it. Everything you type is on this
page, in the order you type it.

**Language:** [English](./virtualbox.md) · [Français](./virtualbox.fr.md)

Since **0.12.0** (not on PyPI yet: [step 2](#2-install-dsoxlab-in-the-vm) says
how to install it), `vm` labs run without `/dev/kvm`. The machines a lab starts are
then **emulated** by QEMU (TCG) instead of virtualized. Every lab behaves the
same, with a real kernel, real disks, SELinux and LVM, but it runs several times
slower. Nothing has to be enabled: dsoxlab notices that `/dev/kvm` is missing
and chooses emulation itself.

---

## What to expect

Measured on 2026-12-02: VirtualBox 7.2, nested virtualization off, a Debian 13
VM with 4 CPUs and 6 GB, catalog `linux`, machine `alma-rhcsa-1.lab`
(AlmaLinux 10).

| Step | Time |
| --- | --- |
| First `provision` of one machine (downloading the images, boot, cloud-init installing its packages) | **about 17 min** |
| From power-on to the machine's login prompt | about 2.5 min |
| `start <lab>` on a machine that already exists | about 1 min |
| `check <lab>` | about 10 s |

Under KVM, each of these takes seconds. The slow part is the **first**
provisioning: a machine you keep (`infra stop --all`, then
`infra start --all`) does not pay it again.

---

## 1. Size the VirtualBox VM

Do this from the host, with the VM **powered off**. Use a terminal on your
computer, not in the VM: PowerShell on Windows (where `VBoxManage` usually sits
in `C:\Program Files\Oracle\VirtualBox\`), a terminal on Linux or macOS. In
PowerShell, set the variable with `$VM = "dsoxlab-appliance-<version>"`; the
`VBoxManage` lines are the same.

```bash
VM="dsoxlab-appliance-<version>"        # or the name of your own VM

VBoxManage modifyvm "$VM" --cpus 4 --cpuexecutioncap 100
VBoxManage modifyvm "$VM" --memory 8192
VBoxManage modifyvm "$VM" --nested-hw-virt off
```

| Setting | Value | Why |
| --- | --- | --- |
| CPUs | **4** or more | each emulated vCPU costs a whole host thread |
| Execution cap | **100%** | below that, emulation becomes unusable |
| Memory | **8192 MB** (6144 at minimum) | the `linux` catalog declares 5120 MB for its three machines |
| Disk | **40 GB** or more | each distribution's cloud image, then one disk per machine |
| Nested VT-x/AMD-V | **off** | VirtualBox's partial nesting makes `/dev/kvm` appear without working: see [Troubleshooting](#troubleshooting) |

To make a disk bigger (VM off, then grow the partition inside the VM):

```bash
VBoxManage modifymedium disk "<path/to/disk.vdi>" --resize 40960
```

### Start the VM and get a terminal in it

Every command from [step 2](#2-install-dsoxlab-in-the-vm) on is typed **inside**
the VM. There are two ways in.

**In the VirtualBox window.** Start the VM with *Start*. The appliance opens an
XFCE desktop: log in as `student` (the first login asks you to replace the
public `dsoxlab` password), then open the terminal, the second icon of the
bottom bar. In your own VM, log in at its console.

**Over SSH from the host**, to copy and paste from this page. VirtualBox's NAT
hides the VM from the host, so forward a host port to the VM's port 22, once:

```bash
VBoxManage modifyvm "$VM" --natpf1 "ssh,tcp,127.0.0.1,2222,,22"   # VM off
VBoxManage startvm "$VM" --type headless                          # or Start, in the window
ssh -p 2222 student@127.0.0.1                                     # your own VM: your user name
```

- **VM already running:** `VBoxManage controlvm "$VM" natpf1 "ssh,tcp,127.0.0.1,2222,,22"`
  adds the same rule without stopping it.
- **`ssh`** is built in on Windows 10 and 11 (PowerShell), Linux and macOS.
- **The appliance** runs an SSH server. Log in once in the VirtualBox window
  first, to replace the public password; SSH then takes the new one. **Your own
  VM** needs one: `sudo apt-get install -y openssh-server`.
- `127.0.0.1` keeps the port on your computer: nothing is exposed to the network.
- To stop the VM cleanly from the host: `VBoxManage controlvm "$VM" acpipowerbutton`.

**`Permission denied (publickey)`**: the VM only accepts SSH keys. Two cases.

- **The VM was given a key** (a cloud image configured through cloud-init, or
  an installer that imported your keys): connect with that key.

  ```bash
  ssh -i <path/to/private-key> -p 2222 <user>@127.0.0.1
  ```

- **You can log in at the VM's console with a password**: allow passwords over
  SSH too, once, in that console:

  ```bash
  echo 'PasswordAuthentication yes' | sudo tee /etc/ssh/sshd_config.d/00-password.conf
  sudo systemctl restart ssh
  ```

  The `00-` prefix matters: sshd keeps the first value it reads, and the
  system's own `PasswordAuthentication no` comes later.

The appliance needs neither: it accepts passwords.

---

## 2. Install dsoxlab in the VM

> **0.12.0 is not published on PyPI.** `uv tool install dsoxlab` installs
> 0.11.6, which has no emulation: its `doctor` says no provider can run here.
> Install this version from the `qemu` branch, as below.

**In your own Debian or Ubuntu VM**, the prerequisites first:

```bash
sudo apt-get update && sudo apt-get install -y curl git python3
curl -LsSf https://astral.sh/uv/install.sh | sh
exec "$SHELL" -l                       # puts ~/.local/bin on the PATH
```

**In [the appliance](./appliance.md)**, they are already there: its first boot
installed uv, and dsoxlab 0.11.6 from PyPI, which the command below replaces.

Then, from the `qemu` branch (needs git and network access):

```bash
uv tool install --force --reinstall "git+https://github.com/VolodiaPG/dsoxlab@qemu"
```

```bash
dsoxlab --version                      # dsoxlab 0.12.0
```

To update later, run the same command again. Do not run `uv tool install
dsoxlab` without a source: that would bring back 0.11.6 from PyPI.

---

## 3. Check the machine

```bash
grep -cw -e vmx -e svm /proc/cpuinfo   # 0: no hardware virtualization, as expected
ls /dev/kvm                            # "No such file or directory", as expected
```

---

## 4. Install a catalog, then everything it needs

```bash
dsoxlab catalog add linux              # or another catalog: dsoxlab catalog list
cd ~/.local/share/dsoxlab/catalogs/linux
dsoxlab doctor                         # what is missing
dsoxlab doctor --fix --yes             # libvirt, QEMU, EFI firmware, disk pool, Terraform, Ansible collections, SSH key
```

`--fix` adds your account to the `libvirt` group. That only takes effect in a
**new session**: log out and back in (or reboot), then:

```bash
cd ~/.local/share/dsoxlab/catalogs/linux
dsoxlab doctor                         # "Everything is ready"
dsoxlab doctor -v | grep -A1 "Hardware virtualization"
```

The last line should say:

```text
✔ Hardware virtualization : /dev/kvm is absent: the VMs will run under software emulation (QEMU TCG). …
```

---

## 5. Play a lab

```bash
dsoxlab list-labs                      # the catalog's labs
dsoxlab start l4-selinux-boolean-port  # provisions its machine if needed, then opens the session
```

On the first provisioning, dsoxlab prints:

```text
⚠ No hardware virtualization: the machines run under software emulation (QEMU
TCG). Booting takes several minutes per machine, which is not a failure: dsoxlab
waits up to 20 minutes for SSH (DSOXLAB_HOST_READY_TIMEOUT changes it).
```

That warning is expected. Let it run. In the session:

```bash
dsoxlab course                         # the lesson
dsoxlab challenge                      # the mission
dsoxlab ssh alma-rhcsa-1.lab           # a shell on the lab machine
dsoxlab check                          # the tests, and the score
dsoxlab hint                           # a hint, at the cost of points
dsoxlab submit                         # final submission
```

To bring up **one** machine without starting a lab (provisioning one at a time
spreads the waiting):

```bash
dsoxlab provision --host alma-rhcsa-1.lab
```

---

## 6. Follow a machine that is starting

In a second terminal in the VM, while `provision` or `start` is waiting:

```bash
sudo virsh list --all                                  # the machines, and their state
sudo virsh dumpxml alma-rhcsa-1.lab | grep -E "<domain|<cpu"   # type='qemu', mode='maximum': emulation
sudo virsh domifaddr alma-rhcsa-1.lab --source lease   # an address: the machine has booted
top -bn1 | grep qemu                                   # emulation uses about one host core per vCPU
```

Once the machine answers over SSH, watch cloud-init, which is the longest part:

```bash
dsoxlab ssh alma-rhcsa-1.lab
sudo cloud-init status --wait          # returns when the configuration is done
sudo tail -f /var/log/cloud-init-output.log
```

---

## 7. Keep the machines between two sessions

Re-provisioning costs the slow part again. Stop the machines instead of
destroying them:

```bash
dsoxlab infra stop --all               # clean shutdown, disks kept, memory freed
dsoxlab infra start --all              # start again: returns at once, the boot takes about 2 min
dsoxlab infra status                   # who answers over SSH; rerun it until the machine does
dsoxlab infra pause --all              # freeze them: CPU freed, memory kept
```

Before shutting the VirtualBox VM down, run `dsoxlab infra stop --all`: the
machines then stop cleanly, and `dsoxlab infra start --all` brings them back at
the next session.

To start over completely:

```bash
dsoxlab destroy --yes
dsoxlab provision
```

---

## The settings that apply here

They are environment variables, set in the VM's `~/.bashrc` to make them
permanent:

| Variable | Default | When to change it |
| --- | --- | --- |
| `DSOXLAB_ACCEL` | `auto`: `kvm` if `/dev/kvm` exists, `tcg` otherwise | `tcg` when `/dev/kvm` appears without working (VirtualBox's partial nesting); `kvm` to refuse emulation |
| `DSOXLAB_HOST_READY_TIMEOUT` | `1200` under emulation (180 under KVM) | raise it if several machines boot at once on a small VM |

```bash
echo 'export DSOXLAB_ACCEL=tcg' >> ~/.bashrc
echo 'export DSOXLAB_HOST_READY_TIMEOUT=1800' >> ~/.bashrc
exec "$SHELL" -l
```

A machine keeps the mode it was **created** in. After changing `DSOXLAB_ACCEL`,
or enabling nesting, recreate it so the change applies:

```bash
dsoxlab destroy --yes && dsoxlab provision
```

---

## Troubleshooting

| Symptom | Cause | What to do |
| --- | --- | --- |
| `doctor` says no provider can run here | dsoxlab 0.11.6 from PyPI, or a catalog that only declares `incus` (Incus cannot emulate) | `dsoxlab --version`, then reinstall 0.12.0 as in [step 2](#2-install-dsoxlab-in-the-vm); for an Incus-only catalog, nothing works without nesting |
| `ssh -p 2222` says `Permission denied (publickey)` | the VM only accepts keys, as cloud images do | use its key, or allow passwords: [step 1](#start-the-vm-and-get-a-terminal-in-it) |
| `ssh -p 2222` reaches another machine, or `VBoxManage` says the port is in use | another VM already forwards port 2222 | pick another port, `2223` for example, in both the `natpf1` rule and `ssh -p` |
| A machine burns a core at 100% and never gets an address | nested virtualization is ticked: `/dev/kvm` exists, but VirtualBox only half supports it | `export DSOXLAB_ACCEL=tcg`, then `dsoxlab destroy --yes && dsoxlab provision`, or untick nesting with the VM off |
| `Host readiness timed out` | several machines booted at once on too few CPUs | `DSOXLAB_HOST_READY_TIMEOUT=1800 dsoxlab provision`, or `provision --host` one machine at a time |
| `doctor` still red on the groups after `--fix` | the new group only applies to a new session | log out and back in |
| `doctor` shows "RAM … MB free / … MB declared" in red | the VirtualBox VM is too small for the whole catalog | `--memory 8192` ([step 1](#1-size-the-virtualbox-vm)), or provision only the lab's machine |
| VirtualBox shows a **green turtle** in its status bar | VirtualBox is running on top of Hyper-V: the VM itself is slow | expected on such a Windows; everything works, more slowly still |
| Everything is very slow | execution cap below 100%, or too few CPUs | `VBoxManage modifyvm "$VM" --cpus 4 --cpuexecutioncap 100`, VM off |

In every case, the useful report for an issue:

```bash
dsoxlab support                        # anonymised diagnostic, ready to paste
```

---

## If you can enable nesting after all

Emulation is the fallback, not the goal. Where VT-x/AMD-V can be passed to the
VM (Windows without Hyper-V, Linux, Intel macOS), the machines start in seconds.
[Step 4 of the appliance page](./appliance.md#step-4--for-vm-labs-enable-nested-virtualization)
covers it. If the machines hang after you enable it, come back here and use
`DSOXLAB_ACCEL=tcg`.
