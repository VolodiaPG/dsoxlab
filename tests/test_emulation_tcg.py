"""Les labs ``vm`` sans ``/dev/kvm`` : QEMU émule la machine (TCG).

Le poste qui l'a motivé : une appliance VirtualBox sur un Windows où Hyper-V
garde la virtualisation matérielle pour lui. Aucune virtualisation imbriquée,
donc aucun ``/dev/kvm``, et avant ce changement aucun lab ``vm`` jouable.

Mesuré le 2026-12-02 dans une VM VirtualBox 7.2 sans imbrication (Debian 13,
4 vCPU) : ``doctor --fix`` installe le socle KVM, et ``provision`` démarre une
AlmaLinux 10 en ``-accel tcg -cpu max``.

Ce qui est prouvé ici : le choix de l'accélération (périphérique, variable),
les variables passées au template, le template lui-même, et l'allongement des
délais d'attente, qui sinon réinitialisaient une machine en plein démarrage.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from dsoxlab.infra import inventory, libvirt, terraform
from dsoxlab.models import RepoMetadata
from dsoxlab.services import vm

GABARIT_KVM = Path(terraform.__file__).resolve().parent.parent / "templates" / "terraform" / "kvm"


@pytest.fixture
def sans_kvm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    device = tmp_path / "kvm"
    monkeypatch.setattr(libvirt, "KVM_DEVICE", device)
    return device


@pytest.fixture
def avec_kvm(sans_kvm: Path) -> Path:
    sans_kvm.touch()
    return sans_kvm


def _meta_kvm(racine: Path) -> RepoMetadata:
    from dsoxlab.discovery.repo import read_repo_metadata

    (racine / "meta.yml").write_text(
        "repo:\n  id: sentinelle\n  category: domaine\n"
        "infra:\n  provider: kvm\n  network: reseau\n  cidr: 10.10.10.0/24\n"
        "  hosts:\n    - name: hote.lab\n      distro: alma10\n",
        encoding="utf-8",
    )
    meta = read_repo_metadata(racine)
    assert meta is not None
    return meta


# ── le choix de l'accélération ───────────────────────────────────────────────


def test_kvm_quand_le_peripherique_existe(avec_kvm: Path) -> None:
    assert libvirt.acceleration() == libvirt.ACCEL_KVM
    assert not libvirt.emulation()


def test_tcg_quand_le_peripherique_manque(sans_kvm: Path) -> None:
    assert libvirt.acceleration() == libvirt.ACCEL_TCG
    assert libvirt.emulation()


@pytest.mark.parametrize(("valeur", "attendu"), [
    ("tcg", libvirt.ACCEL_TCG),
    ("TCG", libvirt.ACCEL_TCG),
    ("kvm", libvirt.ACCEL_KVM),
    ("auto", libvirt.ACCEL_KVM),
    ("", libvirt.ACCEL_KVM),
    ("n'importe quoi", libvirt.ACCEL_KVM),
])
def test_la_variable_l_emporte_avec_dev_kvm(
    avec_kvm: Path, monkeypatch: pytest.MonkeyPatch, valeur: str, attendu: str,
) -> None:
    """``tcg`` sert la VirtualBox dont l'imbrication fait apparaître /dev/kvm
    sans faire tourner de VM ; une valeur inconnue ne casse rien."""
    monkeypatch.setenv(libvirt.ACCEL_ENV, valeur)
    assert libvirt.acceleration() == attendu


def test_kvm_force_sans_peripherique_refuse_l_emulation(
    sans_kvm: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(libvirt.ACCEL_ENV, "kvm")
    assert libvirt.acceleration() == libvirt.ACCEL_KVM


def test_le_peripherique_passe_en_argument_est_celui_mesure(tmp_path: Path) -> None:
    present = tmp_path / "present"
    present.touch()
    assert libvirt.acceleration(present) == libvirt.ACCEL_KVM
    assert libvirt.acceleration(tmp_path / "absent") == libvirt.ACCEL_TCG


def test_les_variables_du_domaine() -> None:
    assert libvirt.domaine_tf(libvirt.ACCEL_KVM) == {
        "domain_type": "kvm", "cpu_mode": "host-passthrough",
    }
    # host-passthrough n'existe pas sans KVM ; qemu64 bloquerait AlmaLinux 10
    # (x86-64-v3) dans /init : `maximum` donne le `-cpu max` de QEMU.
    assert libvirt.domaine_tf(libvirt.ACCEL_TCG) == {
        "domain_type": "qemu", "cpu_mode": "maximum",
    }


# ── les variables Terraform et le template ───────────────────────────────────


@pytest.mark.parametrize(("present", "type_", "cpu"), [
    (True, "kvm", "host-passthrough"),
    (False, "qemu", "maximum"),
])
def test_write_tfvars_porte_l_acceleration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sans_kvm: Path,
    present: bool, type_: str, cpu: str,
) -> None:
    if present:
        sans_kvm.touch()
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "etat"))
    monkeypatch.setattr(terraform.libvirt, "efi_loader", lambda: "/OVMF.fd")

    variables = json.loads(
        terraform.write_tfvars(_meta_kvm(tmp_path)).read_text(encoding="utf-8")
    )

    assert variables["domain_type"] == type_
    assert variables["cpu_mode"] == cpu


def test_le_template_lit_l_acceleration_et_ne_recree_pas_une_machine() -> None:
    """Changer l'accélération du poste (activer l'imbrication, par exemple) ne
    doit pas recréer les machines qui tournent : l'apprenant perdrait son
    travail pour un réglage qu'il n'a pas touché."""
    main = (GABARIT_KVM / "main.tf").read_text(encoding="utf-8")
    domaine = main[main.index('resource "libvirt_domain" "host"'):]
    domaine = domaine[:domaine.index("\n}\n")]

    assert re.search(r"^\s*type\s*=\s*var\.domain_type\s*$", domaine, re.MULTILINE)
    assert re.search(r"mode\s*=\s*var\.cpu_mode", domaine)
    assert '"kvm"' not in domaine and "host-passthrough\"" not in domaine
    figes = re.search(r"ignore_changes\s*=\s*\[([^\]]*)\]", domaine)
    assert figes is not None
    assert {"autostart", "type", "cpu"} <= {a.strip() for a in figes.group(1).split(",")}

    variables = (GABARIT_KVM / "variables.tf").read_text(encoding="utf-8")
    assert 'variable "domain_type"' in variables
    assert 'variable "cpu_mode"' in variables


# ── les délais d'attente ─────────────────────────────────────────────────────


def test_en_emulation_les_delais_d_attente_s_allongent(
    tmp_path: Path, sans_kvm: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sous TCG, sshd répond après plusieurs minutes : le reset à 60 s aurait
    réinitialisé une machine saine en plein démarrage, et 180 s l'abandonnait."""
    monkeypatch.delenv(inventory.HOST_READY_TIMEOUT_ENV, raising=False)
    meta = _meta_kvm(tmp_path)

    assert inventory._delais_d_attente(meta, None, None) == (
        inventory.HOST_READY_TIMEOUT_EMULATION, inventory.RESET_AFTER_EMULATION,
    )


def test_sous_kvm_les_delais_d_attente_ne_changent_pas(
    tmp_path: Path, avec_kvm: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(inventory.HOST_READY_TIMEOUT_ENV, raising=False)
    meta = _meta_kvm(tmp_path)

    assert inventory._delais_d_attente(meta, None, None) == (
        inventory.HOST_READY_TIMEOUT_DEFAULT, inventory.RESET_AFTER_DEFAULT,
    )


def test_en_emulation_une_valeur_explicite_reste_celle_de_l_utilisateur(
    tmp_path: Path, sans_kvm: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    meta = _meta_kvm(tmp_path)
    monkeypatch.setenv(inventory.HOST_READY_TIMEOUT_ENV, "90")
    assert inventory._delais_d_attente(meta, None, 30.0) == (90.0, 30.0)
    assert inventory._delais_d_attente(meta, 42.0, None)[0] == 42.0


def test_hors_kvm_l_emulation_ne_compte_pas(
    tmp_path: Path, sans_kvm: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Incus et les clouds ne passent pas par QEMU de ce poste."""
    monkeypatch.delenv(inventory.HOST_READY_TIMEOUT_ENV, raising=False)
    meta = _meta_kvm(tmp_path)
    meta.infra.provider = "incus"

    assert inventory._delais_d_attente(meta, None, None) == (
        inventory.HOST_READY_TIMEOUT_DEFAULT, inventory.RESET_AFTER_DEFAULT,
    )


# ── dsoxlab vm ───────────────────────────────────────────────────────────────


def test_vm_prend_kvm_sans_peripherique_plutot_qu_incus(
    sans_kvm: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Incus ne démarre aucune VM sans /dev/kvm ; QEMU, si, en émulant."""
    monkeypatch.setattr(vm.shutil, "which", lambda nom: f"/usr/bin/{nom}")

    assert vm.provider_par_defaut() == "kvm"

    monkeypatch.setenv(libvirt.ACCEL_ENV, "kvm")
    assert vm.provider_par_defaut() == "incus"
