#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RAM Cleaner - version ligne de commande (Windows).

Le moteur est dans ram_core.py, l'interface graphique dans ram_cleaner_gui.py.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import os
import sys
import time

import ram_core as core


# ---------------------------------------------------------------------------
# Couleurs
# ---------------------------------------------------------------------------

class C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    CYAN = "\033[96m"
    GREY = "\033[90m"


def _enable_vt() -> bool:
    if os.environ.get("NO_COLOR") or not sys.stdout.isatty():
        return False
    try:
        import ctypes
        import ctypes.wintypes as w

        k32 = ctypes.WinDLL("kernel32")
        k32.GetStdHandle.restype = w.HANDLE
        h = k32.GetStdHandle(-11)
        mode = w.DWORD()
        if not k32.GetConsoleMode(h, ctypes.byref(mode)):
            return False
        return bool(k32.SetConsoleMode(h, mode.value | 0x4))
    except Exception:
        return False


if not _enable_vt():
    for _n in dir(C):
        if _n.isupper():
            setattr(C, _n, "")


def bar(percent: float, width: int = 24) -> str:
    filled = max(0, min(width, int(round(percent / 100 * width))))
    return "[" + "#" * filled + "." * (width - filled) + "]"


def rule(title: str = "") -> None:
    if title:
        print(f"\n{C.BOLD}{title}{C.RESET}")
    print(C.GREY + "-" * 78 + C.RESET)


def table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    print(C.GREY + "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers)) + C.RESET)
    print(C.GREY + "  ".join("-" * wd for wd in widths) + C.RESET)
    for row in rows:
        print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def print_ram(state: dict | None = None) -> dict:
    state = state or core.memory()
    print(
        f"{C.BOLD}RAM{C.RESET} {bar(state['percent'])} "
        f"{core.human(state['used'])} / {core.human(state['total'])} utilises "
        f"({state['percent']} %) - {C.GREEN}{core.human(state['free'])} libres{C.RESET}"
    )
    return state


def shorten(path: str, width: int = 46) -> str:
    if not path:
        return "?"
    return path if len(path) <= width else "..." + path[-(width - 3):]


def confirm(question: str, assume_yes: bool = False) -> bool:
    if assume_yes:
        return True
    try:
        answer = input(f"{question} {C.DIM}[oui/non]{C.RESET} ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    return answer in {"o", "oui", "y", "yes"}


# ---------------------------------------------------------------------------
# Commandes
# ---------------------------------------------------------------------------

def cmd_scan(args, rules: core.Rules) -> None:
    print_ram()
    procs = core.scan(rules)
    s = core.summarize(procs, args.min_mb)

    rule(f"Bloatwares d'arriere-plan ({s.bloat_count})")
    if s.bloat:
        table(
            ["PROCESSUS", "PID", "RAM", "PRIVE", "AGE", "RAISON"],
            [
                [p.name[:34], str(p.pid), core.human(p.working_set),
                 core.human(p.private), core.human_age(p.age_minutes), p.reason]
                for p in s.bloat[: args.top]
            ],
        )
        print(f"  {C.GREEN}Recuperable tout de suite : {core.human(s.bloat_bytes)}{C.RESET}")
    else:
        print("  Aucun bloatware connu en cours.")

    rule(f"Arriere-plan non reconnu ({len(s.unknown)}) - non touche par defaut")
    if s.unknown:
        table(
            ["PROCESSUS", "PID", "RAM", "PRIVE", "AGE", "CHEMIN"],
            [
                [p.name[:34], str(p.pid), core.human(p.working_set),
                 core.human(p.private), core.human_age(p.age_minutes), shorten(p.path)]
                for p in s.unknown[: args.top]
            ],
        )
        if len(s.unknown) > args.top:
            print(f"  {C.DIM}... et {len(s.unknown) - args.top} autres (--top N){C.RESET}")
    else:
        print("  Rien.")

    print(
        f"\n  {s.total_procs} processus analyses, {s.protected_count} proteges, "
        f"{core.human(sum(p.working_set for p in procs))} de working set au total."
    )
    print(f"  Optimisation possible (trim > {args.min_mb} Mo) : {core.human(s.trim_bytes)}.")


def cmd_clean(args, rules: core.Rules) -> None:
    print_ram()
    procs = core.scan(rules)
    targets = [p for p in procs if p.verdict == core.SUR]
    if args.aggressive:
        targets += _pick_unknowns([p for p in procs if p.verdict == core.INCONNU])
    if not targets:
        print("  Rien a nettoyer : aucun bloatware detecte.")
        return

    rule("Processus a terminer")
    table(
        ["TYPE", "PROCESSUS", "PID", "RAM", "AGE"],
        [[core.VERDICT_LABEL[p.verdict].upper(), p.name[:32], str(p.pid),
          core.human(p.working_set), core.human_age(p.age_minutes)] for p in targets],
    )
    print(f"\n  Total : {C.BOLD}{core.human(sum(p.working_set for p in targets))}{C.RESET}")

    if args.dry_run:
        print(f"  {C.YELLOW}[dry-run] aucun processus n'a ete termine.{C.RESET}")
        return
    if not confirm(f"Terminer ces {len(targets)} processus ?", args.yes):
        print("  Annule.")
        return

    ok = 0
    for p in targets:
        success, msg = core.terminate(p)
        if success:
            ok += 1
            core.log(f"CLI-KILL {p.pid} {p.name}")
            print(f"  {C.GREEN}termine{C.RESET} {p.name} ({p.pid}) - {core.human(p.working_set)}")
        else:
            print(f"  {C.YELLOW}echec{C.RESET}   {p.name} ({p.pid}) : {msg}")
    print(f"\n  {ok} termine(s), {len(targets) - ok} echec(s).")


def _pick_unknowns(unknowns: list[core.Proc]) -> list[core.Proc]:
    if not unknowns:
        return []
    print(f"\n  {len(unknowns)} processus d'arriere-plan non reconnus.")
    print(f"  {C.DIM}o = terminer, Entree = garder.{C.RESET}")
    chosen = []
    for p in unknowns:
        try:
            ans = input(
                f"   ? {p.name} ({p.pid}) {core.human(p.working_set)} "
                f"depuis {core.human_age(p.age_minutes)} [o/N] "
            ).strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if ans in {"o", "oui", "y", "yes"}:
            chosen.append(p)
    return chosen


def cmd_trim(args, rules: core.Rules) -> None:
    before = print_ram()
    procs = core.scan(rules)
    print(f"  Optimisation des working sets (> {args.min_mb} Mo)...")
    if args.dry_run:
        targets = [p for p in procs if p.verdict != core.PROTEGE
                   and p.working_set >= args.min_mb * core.MB]
        if not targets:
            print("  Aucun processus au-dessus du seuil.")
        for p in targets:
            print(f"  [dry-run] {p.name} ({p.pid}) - {core.human(p.working_set)}")
        print(f"  {C.YELLOW}[dry-run] rien n'a ete modifie.{C.RESET}")
        return

    items = core.trim(
        procs, args.min_mb,
        progress=(lambda s: print("  " + s)) if args.verbose else None,
    )
    freed = sum(i.freed for i in items)
    done = sum(1 for i in items if i.ok)
    if not items:
        print("  Aucun processus au-dessus du seuil.")
    else:
        print(f"  {done} processus optimises, {C.GREEN}{core.human(freed)}{C.RESET} liberes.")
    time.sleep(0.4)
    after = print_ram()
    diff = after["free"] - before["free"]
    if diff > 0:
        print(f"  {C.GREEN}+{core.human(diff)} de RAM disponible{C.RESET}")


def cmd_auto(args, rules: core.Rules) -> None:
    before = print_ram()
    procs = core.scan(rules)
    targets = [p for p in procs if p.verdict == core.SUR]
    if targets and not args.dry_run:
        if confirm(f"Terminer {len(targets)} bloatware(s) ?", args.yes):
            for p in targets:
                ok, _ = core.terminate(p)
                if ok:
                    core.log(f"CLI-KILL {p.pid} {p.name}")
                    print(f"  {C.GREEN}termine{C.RESET} {p.name} ({p.pid})")
    elif targets:
        print(f"  [dry-run] {len(targets)} bloatware(s) seraient termines.")

    procs = core.scan(rules)
    if not args.dry_run:
        items = core.trim(procs, args.min_mb)
        print(f"  {len(items)} processus optimises, {core.human(sum(i.freed for i in items))} liberes.")
        time.sleep(0.4)
        after = print_ram()
        diff = after["free"] - before["free"]
        print(f"  Bilan : {C.BOLD}{'+' if diff >= 0 else ''}{core.human(diff)}{C.RESET} de RAM disponible.")


def cmd_watch(args, rules: core.Rules) -> None:
    interval = max(30, args.interval)
    print(f"{C.BOLD}Surveillance toutes les {interval} s - Ctrl+C pour arreter{C.RESET}")
    try:
        while True:
            stamp = _dt.datetime.now().strftime("%H:%M:%S")
            state = print_ram()
            procs = core.scan(rules)
            if args.kill:
                for p in [p for p in procs if p.verdict == core.SUR]:
                    ok, _ = core.terminate(p)
                    if ok:
                        core.log(f"WATCH-KILL {p.pid} {p.name}")
                        print(f"  [{stamp}] termine {p.name} ({p.pid})")
            items = core.trim(procs, args.min_mb)
            print(f"  [{stamp}] trim : {len(items)} processus, "
                  f"{core.human(sum(i.freed for i in items))}")
            if state["percent"] >= args.max_percent:
                print(f"  {C.YELLOW}Memoire encore a {state['percent']} %{C.RESET}")
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n  Arrete.")


# ---------------------------------------------------------------------------
# Menu
# ---------------------------------------------------------------------------

def menu(args, rules: core.Rules) -> None:
    print(f"""
{C.CYAN}+--------------------------------------------------------------+
|                  RAM CLEANER - Windows                       |
+--------------------------------------------------------------+{C.RESET}""")
    while True:
        print()
        print_ram()
        procs = core.scan(rules)
        s = core.summarize(procs, args.min_mb)
        print(
            f"  {C.DIM}{s.total_procs} processus | {s.bloat_count} bloatwares "
            f"({core.human(s.bloat_bytes)}) | {len(s.unknown)} inconnus | "
            f"{s.trim_count} optimisables ({core.human(s.trim_bytes)}){C.RESET}"
        )
        print(
            f"""
  {C.BOLD}1{C.RESET}  Analyser en detail
  {C.BOLD}2{C.RESET}  Nettoyer les bloatwares d'arriere-plan ({s.bloat_count})
  {C.BOLD}3{C.RESET}  Liberer la RAM sans rien tuer (trim)
  {C.BOLD}4{C.RESET}  Nettoyage complet (2 + 3)
  {C.BOLD}5{C.RESET}  Mode agressif : choisir les processus inconnus a la main
  {C.BOLD}6{C.RESET}  Ouvrir l'interface graphique
  {C.BOLD}7{C.RESET}  Relancer en administrateur
  {C.BOLD}q{C.RESET}  Quitter"""
        )
        try:
            choice = input("\n  Choix > ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return

        if choice == "1":
            cmd_scan(args, rules)
        elif choice == "2":
            cmd_clean(args, rules)
        elif choice == "3":
            cmd_trim(args, rules)
        elif choice == "4":
            cmd_auto(args, rules)
        elif choice == "5":
            args.aggressive = True
            cmd_clean(args, rules)
            args.aggressive = False
        elif choice == "6":
            launch_gui()
            return
        elif choice == "7":
            relaunch_as_admin(args)
            return
        elif choice in {"q", "quit", "exit"}:
            return
        else:
            print("  Choix invalide.")


def launch_gui() -> None:
    try:
        import ram_cleaner_gui  # noqa: F401
    except ImportError:
        print("  PySide6 n'est pas installe : pip install PySide6")
        return
    code = ram_cleaner_gui.main([])
    raise SystemExit(code)


def relaunch_as_admin(args) -> None:
    import ctypes

    exe = sys.executable
    script = str(core.app_dir() / "ram_cleaner.py")
    params = f'"{script}"' + (" " + " ".join(args.raw_args) if args.raw_args else "")
    try:
        if ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1) <= 32:
            print(f"  {C.RED}Elevation refusee.{C.RESET}")
    except Exception as exc:
        print(f"  {C.RED}Impossible de relancer : {exc}{C.RESET}")


# ---------------------------------------------------------------------------
# Entree
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ram_cleaner",
        description="Nettoyeur de RAM et de taches d'arriere-plan inutiles (Windows).",
        epilog=(
            "exemples:\n"
            "  python ram_cleaner.py                 menu interactif\n"
            "  python ram_cleaner.py gui             interface graphique\n"
            "  python ram_cleaner.py scan --top 40   inventaire\n"
            "  python ram_cleaner.py clean --dry-run simulation\n"
            "  python ram_cleaner.py trim            libere la RAM, ne tue rien\n"
            "  python ram_cleaner.py auto --yes      clean + trim sans question\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "command", nargs="?", default=None,
        choices=["scan", "list", "clean", "trim", "auto", "watch", "menu", "gui"],
        help="action (defaut : menu)",
    )
    p.add_argument("--dry-run", action="store_true", help="montre sans agir")
    p.add_argument("--yes", "-y", action="store_true", help="pas de confirmation")
    p.add_argument("--aggressive", action="store_true",
                   help="choisir les processus inconnus a la main")
    p.add_argument("--verbose", "-v", action="store_true", help="details")
    p.add_argument("--top", type=int, default=20, help="lignes affichees (defaut 20)")
    p.add_argument("--min-mb", type=int, default=40, help="seuil trim en Mo (defaut 40)")
    p.add_argument("--interval", type=int, default=600, help="intervalle watch (s)")
    p.add_argument("--max-percent", type=int, default=85, help="alerte RAM watch (%%)")
    p.add_argument("--kill", action="store_true", help="watch : tue les bloatwares")
    return p


def main(argv: list[str] | None = None) -> int:
    if os.name != "nt":
        print("Cet outil cible Windows uniquement.")
        return 2
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    args.raw_args = argv
    rules = core.Rules.load()
    for note in rules.notes:
        print(f"{C.YELLOW}! {note}{C.RESET}")
    if not core.is_admin():
        print(f"{C.DIM}(non administrateur : certains processus seront refuses){C.RESET}")

    try:
        if args.command in ("scan", "list"):
            cmd_scan(args, rules)
        elif args.command == "clean":
            cmd_clean(args, rules)
        elif args.command == "trim":
            cmd_trim(args, rules)
        elif args.command == "auto":
            cmd_auto(args, rules)
        elif args.command == "watch":
            cmd_watch(args, rules)
        elif args.command == "gui":
            launch_gui()
        elif args.command == "menu":
            menu(args, rules)
        else:
            if sys.stdin.isatty():
                menu(args, rules)
            else:
                cmd_scan(args, rules)
    except KeyboardInterrupt:
        print("\nInterrompu.")
        return 130
    except Exception as exc:
        print(f"{C.RED}Erreur : {exc}{C.RESET}")
        if args.verbose:
            raise
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
