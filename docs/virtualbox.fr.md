# Les labs `vm` sous VirtualBox, sans virtualisation imbriquée

**Public :** l'apprenant qui joue dsoxlab dans une machine virtuelle VirtualBox
dont la virtualisation imbriquée est coupée ou impossible : un Windows où
Hyper-V, WSL2, la Plateforme de machine virtuelle ou l'intégrité de la mémoire
tient VT-x/AMD-V, un processeur qui ne l'expose pas, ou une politique qui
l'interdit. Tout ce que vous tapez est sur cette page, dans l'ordre où vous le
tapez.

**Langue :** [English](./virtualbox.md) · [Français](./virtualbox.fr.md)

Depuis la **0.12.0** (pas encore sur PyPI : l'[étape 2](#2-installer-dsoxlab-dans-la-vm)
dit comment l'installer), les labs `vm` tournent sans `/dev/kvm`. Les machines qu'un
lab démarre sont alors **émulées** par QEMU (TCG) au lieu d'être virtualisées.
Chaque lab se comporte de même, avec un vrai noyau, de vrais disques, SELinux et
LVM, mais il tourne plusieurs fois plus lentement. Rien n'est à activer : dsoxlab
constate l'absence de `/dev/kvm` et choisit l'émulation de lui-même.

---

## À quoi s'attendre

Mesuré le 2026-12-02 : VirtualBox 7.2, virtualisation imbriquée coupée, une VM
Debian 13 de 4 processeurs et 6 Go, catalogue `linux`, machine
`alma-rhcsa-1.lab` (AlmaLinux 10).

| Étape | Durée |
| --- | --- |
| Premier `provision` d'une machine (téléchargement des images, démarrage, cloud-init qui installe ses paquets) | **environ 17 min** |
| De la mise sous tension à l'invite de connexion de la machine | environ 2 min 30 |
| `start <lab>` sur une machine qui existe déjà | environ 1 min |
| `check <lab>` | environ 10 s |

Sous KVM, chacune de ces étapes prend quelques secondes. La partie lente est le
**premier** provisionnement : une machine qu'on garde (`infra stop --all`,
puis `infra start --all`) ne le repaie pas.

---

## 1. Dimensionner la VM VirtualBox

Depuis l'hôte, VM **éteinte**. Utilisez un terminal sur votre ordinateur, pas
dans la VM : PowerShell sous Windows (où `VBoxManage` se trouve en général dans
`C:\Program Files\Oracle\VirtualBox\`), un terminal sous Linux ou macOS. Sous
PowerShell, posez la variable par `$VM = "dsoxlab-appliance-<version>"` ; les
lignes `VBoxManage` restent les mêmes.

```bash
VM="dsoxlab-appliance-<version>"        # ou le nom de votre propre VM

VBoxManage modifyvm "$VM" --cpus 4 --cpuexecutioncap 100
VBoxManage modifyvm "$VM" --memory 8192
VBoxManage modifyvm "$VM" --nested-hw-virt off
```

| Réglage | Valeur | Pourquoi |
| --- | --- | --- |
| Processeurs | **4** ou plus | chaque vCPU émulé coûte un fil d'exécution entier de l'hôte |
| Plafond d'exécution | **100 %** | en dessous, l'émulation devient inutilisable |
| Mémoire | **8192 Mo** (6144 au minimum) | le catalogue `linux` déclare 5120 Mo pour ses trois machines |
| Disque | **40 Go** ou plus | l'image cloud de chaque distribution, puis un disque par machine |
| VT-x/AMD-V imbriqué | **décoché** | l'imbrication partielle de VirtualBox fait apparaître `/dev/kvm` sans qu'il marche : voir [En cas de problème](#en-cas-de-problème) |

Pour agrandir un disque (VM éteinte, puis agrandir la partition dans la VM) :

```bash
VBoxManage modifymedium disk "<chemin/vers/disque.vdi>" --resize 40960
```

### Démarrer la VM et y ouvrir un terminal

Toutes les commandes à partir de l'[étape 2](#2-installer-dsoxlab-dans-la-vm) se
tapent **dans** la VM. Deux façons d'y entrer.

**Dans la fenêtre VirtualBox.** Démarrez la VM par *Démarrer*. L'appliance ouvre
un bureau XFCE : connectez-vous en `student` (la première connexion demande de
remplacer le mot de passe public `dsoxlab`), puis ouvrez le terminal, deuxième
icône de la barre du bas. Dans votre propre VM, connectez-vous à sa console.

**En SSH depuis l'hôte**, pour copier-coller depuis cette page. Le NAT de
VirtualBox cache la VM à l'hôte : redirigez une fois un port de l'hôte vers le
port 22 de la VM :

```bash
VBoxManage modifyvm "$VM" --natpf1 "ssh,tcp,127.0.0.1,2222,,22"   # VM éteinte
VBoxManage startvm "$VM" --type headless                          # ou Démarrer, dans la fenêtre
ssh -p 2222 student@127.0.0.1                                     # votre propre VM : votre nom d'utilisateur
```

- **VM déjà démarrée :** `VBoxManage controlvm "$VM" natpf1 "ssh,tcp,127.0.0.1,2222,,22"`
  ajoute la même règle sans l'arrêter.
- **`ssh`** est fourni avec Windows 10 et 11 (PowerShell), Linux et macOS.
- **L'appliance** fait tourner un serveur SSH. Connectez-vous d'abord une fois
  dans la fenêtre VirtualBox, pour remplacer le mot de passe public ; SSH prend
  ensuite le nouveau. **Votre propre VM** en demande un :
  `sudo apt-get install -y openssh-server`.
- `127.0.0.1` garde le port sur votre ordinateur : rien n'est exposé au réseau.
- Pour arrêter proprement la VM depuis l'hôte : `VBoxManage controlvm "$VM" acpipowerbutton`.

**`Permission denied (publickey)`** : la VM n'accepte que les clés SSH. Deux cas.

- **La VM a reçu une clé** (une image cloud configurée par cloud-init, ou un
  installeur qui a importé vos clés) : connectez-vous avec cette clé.

  ```bash
  ssh -i <chemin/vers/clé-privée> -p 2222 <utilisateur>@127.0.0.1
  ```

- **Vous pouvez vous connecter à la console de la VM avec un mot de passe** :
  autorisez aussi les mots de passe en SSH, une fois, dans cette console :

  ```bash
  echo 'PasswordAuthentication yes' | sudo tee /etc/ssh/sshd_config.d/00-password.conf
  sudo systemctl restart ssh
  ```

  Le préfixe `00-` compte : sshd retient la première valeur qu'il lit, et le
  `PasswordAuthentication no` du système vient après.

L'appliance n'a besoin ni de l'un ni de l'autre : elle accepte les mots de passe.

---

## 2. Installer dsoxlab dans la VM

> **La 0.12.0 n'est pas publiée sur PyPI.** `uv tool install dsoxlab` installe
> la 0.11.6, qui n'a pas l'émulation : son `doctor` dit qu'aucun provider ne
> peut tourner ici. Installez cette version depuis la branche `qemu`, comme
> ci-dessous.

**Dans votre propre VM Debian ou Ubuntu**, les prérequis d'abord :

```bash
sudo apt-get update && sudo apt-get install -y curl git python3
curl -LsSf https://astral.sh/uv/install.sh | sh
exec "$SHELL" -l                       # met ~/.local/bin dans le PATH
```

**Dans [l'appliance](./appliance.fr.md)**, ils y sont déjà : son premier
démarrage a installé uv, et dsoxlab 0.11.6 depuis PyPI, que la commande
ci-dessous remplace.

Puis, depuis la branche `qemu` (demande git et un accès réseau) :

```bash
uv tool install --force --reinstall "git+https://github.com/VolodiaPG/dsoxlab@qemu"
```

```bash
dsoxlab --version                      # dsoxlab 0.12.0
```

Pour mettre à jour ensuite, relancez la même commande. Ne lancez pas
`uv tool install dsoxlab` sans source : cela ramènerait la 0.11.6 de PyPI.

---

## 3. Vérifier la machine

```bash
grep -cw -e vmx -e svm /proc/cpuinfo   # 0 : pas de virtualisation matérielle, c'est attendu
ls /dev/kvm                            # « No such file or directory », c'est attendu
```

---

## 4. Installer un catalogue, puis tout ce qu'il demande

```bash
dsoxlab catalog add linux              # ou un autre catalogue : dsoxlab catalog list
cd ~/.local/share/dsoxlab/catalogs/linux
dsoxlab doctor                         # ce qui manque
dsoxlab doctor --fix --yes             # libvirt, QEMU, firmware EFI, pool de disques, Terraform, collections Ansible, clé SSH
```

`--fix` ajoute votre compte au groupe `libvirt`, ce qui ne vaut que pour une
**nouvelle session** : déconnectez-vous puis reconnectez-vous (ou redémarrez),
puis :

```bash
cd ~/.local/share/dsoxlab/catalogs/linux
dsoxlab doctor                         # « Tout est prêt »
dsoxlab doctor -v | grep -A1 "irtualisation matérielle"
```

La dernière ligne doit dire :

```text
✔ Virtualisation matérielle : /dev/kvm est absent : les VM tourneront en émulation logicielle (QEMU TCG). …
```

---

## 5. Jouer un lab

```bash
dsoxlab list-labs                      # les labs du catalogue
dsoxlab start l4-selinux-boolean-port  # provisionne sa machine au besoin, puis ouvre la session
```

Au premier provisionnement, dsoxlab affiche :

```text
⚠ Pas de virtualisation matérielle : les machines tournent en émulation
logicielle (QEMU TCG). Le démarrage prend plusieurs minutes par machine, et ce
n'est pas une panne : dsoxlab attend SSH jusqu'à 20 minutes
(DSOXLAB_HOST_READY_TIMEOUT le change).
```

Cet avertissement est attendu. Laissez faire. Dans la session :

```bash
dsoxlab course                         # la leçon
dsoxlab challenge                      # la mission
dsoxlab ssh alma-rhcsa-1.lab           # un shell sur la machine du lab
dsoxlab check                          # les tests, et la note
dsoxlab hint                           # un indice, contre des points
dsoxlab submit                         # le rendu final
```

Pour monter **une** machine sans démarrer de lab (en provisionner une à la fois
étale l'attente) :

```bash
dsoxlab provision --host alma-rhcsa-1.lab
```

---

## 6. Suivre une machine qui démarre

Dans un second terminal de la VM, pendant que `provision` ou `start` attend :

```bash
sudo virsh list --all                                  # les machines, et leur état
sudo virsh dumpxml alma-rhcsa-1.lab | grep -E "<domain|<cpu"   # type='qemu', mode='maximum' : émulation
sudo virsh domifaddr alma-rhcsa-1.lab --source lease   # une adresse : la machine a démarré
top -bn1 | grep qemu                                   # l'émulation prend environ un cœur de l'hôte par vCPU
```

Dès que la machine répond en SSH, suivez cloud-init, l'étape la plus longue :

```bash
dsoxlab ssh alma-rhcsa-1.lab
sudo cloud-init status --wait          # rend la main quand la configuration est finie
sudo tail -f /var/log/cloud-init-output.log
```

---

## 7. Garder les machines d'une session à l'autre

Reprovisionner fait repayer la partie lente. Arrêtez les machines plutôt que de
les détruire :

```bash
dsoxlab infra stop --all               # arrêt propre, disques gardés, mémoire libérée
dsoxlab infra start --all              # redémarrage : rend la main tout de suite, le démarrage prend environ 2 min
dsoxlab infra status                   # qui répond en SSH ; relancez-le jusqu'à ce que la machine réponde
dsoxlab infra pause --all              # les figer : processeur libéré, mémoire gardée
```

Avant d'éteindre la VM VirtualBox, lancez `dsoxlab infra stop --all` : les
machines s'arrêtent alors proprement, et `dsoxlab infra start --all` les ramène
à la session suivante.

Pour tout recommencer :

```bash
dsoxlab destroy --yes
dsoxlab provision
```

---

## Les réglages qui comptent ici

Ce sont des variables d'environnement, à poser dans le `~/.bashrc` de la VM pour
les rendre permanentes :

| Variable | Défaut | Quand la changer |
| --- | --- | --- |
| `DSOXLAB_ACCEL` | `auto` : `kvm` si `/dev/kvm` existe, `tcg` sinon | `tcg` quand `/dev/kvm` apparaît sans marcher (l'imbrication partielle de VirtualBox) ; `kvm` pour refuser l'émulation |
| `DSOXLAB_HOST_READY_TIMEOUT` | `1200` en émulation (180 sous KVM) | à relever si plusieurs machines démarrent ensemble sur une petite VM |

```bash
echo 'export DSOXLAB_ACCEL=tcg' >> ~/.bashrc
echo 'export DSOXLAB_HOST_READY_TIMEOUT=1800' >> ~/.bashrc
exec "$SHELL" -l
```

Une machine garde le mode de sa **création**. Après avoir changé
`DSOXLAB_ACCEL`, ou activé l'imbrication, recréez-la pour que le changement
s'applique :

```bash
dsoxlab destroy --yes && dsoxlab provision
```

---

## En cas de problème

| Symptôme | Cause | Que faire |
| --- | --- | --- |
| `doctor` dit qu'aucun provider ne peut tourner ici | dsoxlab 0.11.6 de PyPI, ou un catalogue qui ne déclare qu'`incus` (Incus ne sait pas émuler) | `dsoxlab --version`, puis réinstaller la 0.12.0 comme à l'[étape 2](#2-installer-dsoxlab-dans-la-vm) ; pour un catalogue Incus seul, rien ne marche sans imbrication |
| `ssh -p 2222` répond `Permission denied (publickey)` | la VM n'accepte que les clés, comme les images cloud | utiliser sa clé, ou autoriser les mots de passe : [étape 1](#démarrer-la-vm-et-y-ouvrir-un-terminal) |
| `ssh -p 2222` atteint une autre machine, ou `VBoxManage` dit le port occupé | une autre VM redirige déjà le port 2222 | prendre un autre port, `2223` par exemple, dans la règle `natpf1` comme dans `ssh -p` |
| Une machine occupe un cœur à 100 % et n'obtient jamais d'adresse | l'imbrication est cochée : `/dev/kvm` existe, mais VirtualBox ne la prend qu'à moitié en charge | `export DSOXLAB_ACCEL=tcg`, puis `dsoxlab destroy --yes && dsoxlab provision`, ou décochez l'imbrication, VM éteinte |
| `Délai d'attente dépassé` | plusieurs machines démarrées ensemble sur trop peu de processeurs | `DSOXLAB_HOST_READY_TIMEOUT=1800 dsoxlab provision`, ou `provision --host` une machine à la fois |
| `doctor` reste rouge sur les groupes après `--fix` | le nouveau groupe ne vaut que pour une nouvelle session | déconnectez-vous puis reconnectez-vous |
| `doctor` affiche « RAM … Mo libres / … Mo déclarés » en rouge | la VM VirtualBox est trop petite pour tout le catalogue | `--memory 8192` ([étape 1](#1-dimensionner-la-vm-virtualbox)), ou ne provisionner que la machine du lab |
| VirtualBox affiche une **tortue verte** dans sa barre d'état | VirtualBox tourne au-dessus d'Hyper-V : la VM elle-même est lente | attendu sur un tel Windows ; tout marche, plus lentement encore |
| Tout est très lent | plafond d'exécution sous 100 %, ou trop peu de processeurs | `VBoxManage modifyvm "$VM" --cpus 4 --cpuexecutioncap 100`, VM éteinte |

Dans tous les cas, le rapport utile pour une issue :

```bash
dsoxlab support                        # diagnostic anonymisé, prêt à coller
```

---

## Si vous pouvez finalement activer l'imbrication

L'émulation est le repli, pas le but. Là où VT-x/AMD-V peut être transmis à la VM
(Windows sans Hyper-V, Linux, macOS Intel), les machines démarrent en quelques
secondes. L'[étape 4 de la page de l'appliance](./appliance.fr.md#étape-4--pour-les-labs-vm--activer-la-virtualisation-imbriquée)
le couvre. Si les machines se figent après l'avoir activée, revenez ici et
utilisez `DSOXLAB_ACCEL=tcg`.
