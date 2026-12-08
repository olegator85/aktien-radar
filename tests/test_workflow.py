"""Vorlage der GitHub Action für das Daten-Repo (vorlagen/daten-repo/)."""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import morgen.__main__ as kommandozeile
from hilfen import JETZT, WURZEL, FalscheKi, FalscheNews, falsche_kurse
from morgen import pipeline
from morgen.ki.claude_code import ClaudeCodeAufruf

VORLAGE = WURZEL / "vorlagen" / "daten-repo"
WORKFLOW = VORLAGE / ".github" / "workflows" / "morgenanalyse.yml"
PIPELINE = ["Start prüfen", "Daten laden", "Rechnen", "KI-Auswertung", "Speichern", "Commit und Push"]
SECRETS = {"Daten laden": {"TWELVEDATA_KEY", "FINNHUB_KEY"},
           "KI-Auswertung": {"CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"}}
GIT_OHNE_EINSTELLUNGEN = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
ICH = ("-c", "user.name=Test", "-c", "user.email=test@example.invalid")


def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def schritte() -> list[dict]:
    return workflow()["jobs"]["morgenanalyse"]["steps"]


def schritt(name: str) -> dict:
    return next(s for s in schritte() if s.get("name") == name)


def argumente(name: str, env: dict[str, str]) -> list[str]:
    """Die Kommandozeile eines Pipeline-Schritts nach `python -I -m morgen`, mit eingesetzten Variablen."""
    argv = shlex.split(schritt(name)["run"])
    assert argv[:4] == ["python", "-I", "-m", "morgen"], name
    return [re.sub(r"\$(\w+)", lambda m: env[m.group(1)], a) for a in argv[4:]]


def bash(skript: str, cwd: Path, env: dict[str, str], check=True) -> subprocess.CompletedProcess:
    if shutil.which("bash") is None:
        pytest.skip("kein bash")
    return subprocess.run(["bash", "-e", "-c", skript], cwd=cwd, env=env, capture_output=True, text=True, check=check)


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, env=GIT_OHNE_EINSTELLUNGEN, capture_output=True, text=True,
                          check=True).stdout.strip()


def test_zeitplan_und_knopf():
    w = workflow()
    an = w[True]  # yaml.safe_load liest den Schlüssel „on“ als True
    assert set(an) == {"schedule", "workflow_dispatch"}
    assert an["schedule"] == [{"cron": "17 4 * * 1-5"}, {"cron": "17 5 * * 1-5"}]
    eingaben = an["workflow_dispatch"]["inputs"]
    assert set(eingaben) == {"symbole", "anfrage"}
    assert eingaben["symbole"]["default"] == "alle" and eingaben["anfrage"]["default"] == ""
    assert w["name"] == "Morgenanalyse"
    assert w["run-name"] == ("Morgenanalyse ${{ inputs.anfrage || "
                             "(github.event_name == 'schedule' && 'automatisch' || 'von Hand') }}")


def test_nie_parallel_und_nur_schreibrecht_auf_inhalte():
    w = workflow()
    assert w["concurrency"] == {"group": "morgenanalyse", "cancel-in-progress": False}
    assert w["permissions"] == {"contents": "write"}
    assert list(w["jobs"]) == ["morgenanalyse"]
    job = w["jobs"]["morgenanalyse"]
    assert job["runs-on"] == "ubuntu-latest"
    assert "permissions" not in job and "env" not in job and "env" not in w


def test_schritte_in_reihenfolge():
    s = schritte()
    assert [x.get("name") for x in s[-6:]] == PIPELINE
    assert s[0]["uses"] == "actions/checkout@v7"  # das Daten-Repo, mit Schreibrecht für den Push
    assert s[1]["uses"] == "actions/checkout@v7"
    assert s[1]["with"] == {"repository": "${{ github.repository_owner }}/aktien-radar",
                            "ref": "${{ vars.APP_REF || 'main' }}", "path": "app", "persist-credentials": False}
    python = next(x for x in s if x.get("uses") == "actions/setup-python@v7")
    node = next(x for x in s if x.get("uses") == "actions/setup-node@v7")
    assert python["with"] == {"python-version": "3.12"} and node["with"] == {"node-version": "22"}
    installieren = schritt("Abhängigkeiten installieren")["run"]
    assert 'pip install -q -e "./app[ki]"' in installieren and "npm install -g" in installieren
    assert "@anthropic-ai/claude-code" in installieren
    assert s.index(schritt("Abhängigkeiten installieren")) < s.index(schritt("Start prüfen"))
    beispiel = {"AUSLOESER": "manuell", "SYMBOLE": "alle", "ANFRAGE": ""}
    gelesen = [kommandozeile._parser().parse_args(argumente(name, beispiel)) for name in PIPELINE[:-1]]
    assert [a.name for a in gelesen] == ["start", "daten", "rechnen", "ki", "speichern"]
    assert all(a.befehl == "schritt" and a.ordner == Path("arbeit") and a.daten == Path(".") for a in gelesen)
    assert schritt("Start prüfen")["id"] == "start" and schritt("Speichern")["id"] == "speichern"


def test_daten_repo_wird_beim_jobstart_frisch_ausgecheckt():
    # Ohne ref checkt actions/checkout den Commit vom Auslösen aus. Ein Lauf, der in der Warteschlange stand
    # (Doppeltipp, zwei Aktien kurz nacheinander, verspäteter Zeitplan) oder neu gestartet wird, läse dann ein
    # altes aktuell.json: Abklingzeit und „Heute schon gelaufen“ griffen nicht, und der Push scheiterte am Konflikt.
    # Mit dem Namen des Zweigs holt checkout dessen Stand beim Start des Jobs.
    assert schritte()[0]["with"] == {"ref": "${{ github.ref_name }}"}


def test_keine_eingaben_direkt_im_skript():
    for s in schritte():
        assert "${{" not in s.get("run", ""), s.get("name")
    assert schritt("Start prüfen")["env"] == {
        "AUSLOESER": "${{ github.event_name == 'schedule' && 'auto' || 'manuell' }}",
        "SYMBOLE": "${{ inputs.symbole || 'alle' }}", "ANFRAGE": "${{ inputs.anfrage }}"}


def test_eingaben_kommen_wortgetreu_an(tmp_path):
    """Prüfschwerpunkt 5: ein manipulierter Text im Knopf kommt als ein Wert an und wird nie zum Befehl."""
    attrappe = tmp_path / "bin" / "python"
    attrappe.parent.mkdir()
    attrappe.write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                        "open(os.environ['ARGV_DATEI'], 'w').write(json.dumps(sys.argv[1:]))\n", encoding="utf-8")
    attrappe.chmod(0o755)
    boese = {"SYMBOLE": "RKLB; touch gehackt1", "ANFRAGE": "$(touch gehackt2) `touch gehackt3` -x --symbole=QBTS \"'"}
    env = {**os.environ, "PATH": f"{attrappe.parent}{os.pathsep}{os.environ['PATH']}",
           "ARGV_DATEI": str(tmp_path / "argv.json"), "AUSLOESER": "manuell", **boese}
    bash(schritt("Start prüfen")["run"], tmp_path, env)
    argv = json.loads((tmp_path / "argv.json").read_text(encoding="utf-8"))
    assert argv[:3] == ["-I", "-m", "morgen"]
    a = kommandozeile._parser().parse_args(argv[3:])
    assert (a.name, a.ausloeser, a.symbole, a.anfrage) == ("start", "manuell", boese["SYMBOLE"], boese["ANFRAGE"])
    assert not list(tmp_path.glob("gehackt*"))


def test_schluessel_nur_aus_secrets_und_nur_wo_noetig():
    gefunden = {}
    for s in schritte():
        for name, wert in (s.get("env") or {}).items():
            if "secrets." in str(wert):
                assert wert == f"${{{{ secrets.{name} }}}}"
                gefunden.setdefault(s["name"], set()).add(name)
    assert gefunden == SECRETS
    assert {k: v for k, v in schritt("KI-Auswertung")["env"].items() if "vars." in v} == \
        {"KI_WEG": "${{ vars.KI_WEG }}", "KI_MODELL": "${{ vars.KI_MODELL }}"}
    text = WORKFLOW.read_text(encoding="utf-8")
    assert text.count("secrets.") == 4  # sonst nirgends: nicht in run, with oder if und nicht auf Job-Ebene
    assert "GITHUB_TOKEN" not in text and "github.token" not in text


def test_speichern_auch_nach_fehlschlag():
    assert "if" not in schritt("Start prüfen")
    for name in ("Daten laden", "Rechnen", "KI-Auswertung"):
        assert schritt(name)["if"] == "steps.start.outputs.lauf == 'ja'"
    for name in ("Speichern", "Commit und Push"):
        assert schritt(name)["if"] == "always() && steps.start.outputs.lauf == 'ja'"
    assert schritt("Commit und Push")["env"] == {"LAUF_ID": "${{ steps.speichern.outputs.id }}",
                                                "LAUF_STATUS": "${{ steps.speichern.outputs.status }}"}


def test_zeitlimits_lassen_dem_speichern_zeit():
    job = workflow()["jobs"]["morgenanalyse"]
    limits = {s["name"]: s.get("timeout-minutes") for s in schritte() if "run" in s}
    assert all(isinstance(m, int) and m > 0 for m in limits.values()), limits
    # schöpft jeder Schritt sein Limit aus, bleiben dem Job noch 5 Minuten für Auschecken und Einrichten:
    # „Speichern“ und „Commit und Push“ laufen so immer, statt mit dem Job abgebrochen zu werden
    assert sum(limits.values()) + 5 <= job["timeout-minutes"]
    # ein KI-Aufruf darf sein Zeitlimit ausschöpfen, ohne die übrigen Einordnungen mitzureißen
    assert limits["KI-Auswertung"] * 60 >= ClaudeCodeAufruf("opus", "medium")._zeitlimit + 5 * 60


def test_skripte_sind_gueltiges_bash():
    if shutil.which("bash") is None:
        pytest.skip("kein bash")
    for s in schritte():
        if "run" in s:
            r = subprocess.run(["bash", "-n"], input=s["run"], capture_output=True, text=True)
            assert r.returncode == 0, (s["name"], r.stderr)


def test_vorlage_gitignore_und_readme():
    ignoriert = (VORLAGE / ".gitignore").read_text(encoding="utf-8").split()
    assert {"arbeit/", "app/"} <= set(ignoriert)
    readme = (VORLAGE / "README.md").read_text(encoding="utf-8")
    for text in ("aktien-radar-daten", "vorlagen/daten-repo/", "TWELVEDATA_KEY", "FINNHUB_KEY",
                 "CLAUDE_CODE_OAUTH_TOKEN", "claude setup-token", "APP_REF", "`morgenanalyse`", "`RKLB`",
                 "`KI_MODELL`", "`sonnet`"):
        assert text in readme, text


def test_lauf_mit_den_umgebungen_der_workflow_schritte(tmp_path, monkeypatch):
    """Jeder Schritt bekommt nur seine eigenen Secrets; so wie in der Action laufen die fünf Schritte durch."""
    kurse = falsche_kurse()

    def umgebung_mit_attrappen(daten, env):
        u = pipeline.umgebung_aus(daten, env)  # die echte Auswahl nach den Variablen des Schritts …
        u.kurse = kurse if u.kurse is not None else None  # … mit Attrappen statt Netz
        u.news = FalscheNews() if u.news.key else u.news
        u.ki = FalscheKi() if u.ki is not None else None
        return u

    monkeypatch.setattr(kommandozeile, "umgebung_aus", umgebung_mit_attrappen)
    monkeypatch.setattr(kommandozeile, "jetzt", lambda: JETZT)
    monkeypatch.chdir(tmp_path)  # wie in der Action: das Daten-Repo ist der Arbeitsordner
    werte = {"${{ github.event_name == 'schedule' && 'auto' || 'manuell' }}": "auto",
             "${{ inputs.symbole || 'alle' }}": "alle", "${{ inputs.anfrage }}": "", "${{ vars.KI_WEG }}": "",
             "${{ vars.KI_MODELL }}": ""}
    ausgaben = {}
    for name in PIPELINE[:-1]:
        s = schritt(name)
        if "if" in s:
            assert ausgaben["start"]["lauf"] == "ja"
        env = {k: f"geheim-{k}" if v.startswith("${{ secrets.") else werte[v] for k, v in (s.get("env") or {}).items()}
        for k in ("TWELVEDATA_KEY", "FINNHUB_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "KI_WEG", "KI_MODELL"):
            monkeypatch.delenv(k, raising=False)
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        ausgabe = tmp_path / f"github_output_{len(ausgaben)}_{s.get('id', '')}"
        monkeypatch.setenv("GITHUB_OUTPUT", str(ausgabe))
        assert kommandozeile.main(argumente(name, env)) == 0
        if "id" in s:
            ausgaben[s["id"]] = dict(z.split("=", 1) for z in ausgabe.read_text(encoding="utf-8").splitlines())
    assert ausgaben["speichern"]["status"] == "ok"
    pfad = tmp_path / "laeufe" / "2026" / "12" / f"{ausgaben['speichern']['id']}.json"
    datei = json.loads(pfad.read_text(encoding="utf-8"))
    assert datei["lauf"]["ausloeser"] == "auto" and datei["ki"]["weg"] == "test"
    assert datei["lauf"]["hinweise"] == [] and datei["lauf"]["fehler"] == {}
    assert not any("geheim-" in p.read_text(encoding="utf-8", errors="ignore")
                   for p in tmp_path.rglob("*") if p.is_file() and not p.name.startswith("github_output"))


def test_commit_und_push(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("kein git")
    entfernt, daten, anderer = tmp_path / "entfernt.git", tmp_path / "daten", tmp_path / "anderer"
    git("init", "-q", "--bare", "-b", "main", str(entfernt), cwd=tmp_path)
    git("init", "-q", "-b", "main", str(daten), cwd=tmp_path)
    shutil.copy(VORLAGE / ".gitignore", daten / ".gitignore")
    git("add", "-A", cwd=daten)
    git(*ICH, "commit", "-q", "-m", "Vorlage", cwd=daten)
    git("remote", "add", "origin", str(entfernt), cwd=daten)
    git("push", "-q", "-u", "origin", "main", cwd=daten)
    # während des Laufs landet ein anderer Commit im Daten-Repo (z. B. eine Änderung im Web)
    git("clone", "-q", str(entfernt), str(anderer), cwd=tmp_path)
    (anderer / "README.md").write_text("Notiz\n", encoding="utf-8")
    git("add", "README.md", cwd=anderer)
    git(*ICH, "commit", "-q", "-m", "Notiz", cwd=anderer)
    git("push", "-q", cwd=anderer)
    # der Lauf hinterlässt Ergebnisse, den Arbeitsordner, die ausgecheckte App und eine halbe Datei
    for relativ in ("aktuell.json", "laeufe/2026/12/x.json", "arbeit/lauf.json", "app/engine.js", "bilanz.json.neu"):
        (daten / relativ).parent.mkdir(parents=True, exist_ok=True)
        (daten / relativ).write_text("{}\n", encoding="utf-8")
    env = {**GIT_OHNE_EINSTELLUNGEN, "LAUF_ID": "2026-12-07_0617_auto", "LAUF_STATUS": "teilweise"}
    bash(schritt("Commit und Push")["run"], daten, env)
    assert git("log", "-1", "--format=%s|%an", "main", cwd=entfernt) == \
        "Lauf 2026-12-07_0617_auto (teilweise)|github-actions[bot]"
    assert git("ls-tree", "-r", "--name-only", "main", cwd=entfernt).splitlines() == \
        [".gitignore", "README.md", "aktuell.json", "laeufe/2026/12/x.json"]
    # ohne neue Ergebnisse kein leerer Commit
    vorher = git("rev-parse", "main", cwd=entfernt)
    assert "Nichts zu speichern" in bash(schritt("Commit und Push")["run"], daten, env).stdout
    assert git("rev-parse", "main", cwd=entfernt) == vorher
    # ohne Ausgaben von „Speichern“ (Schritt abgestürzt) bleibt die Nachricht lesbar
    (daten / "aktuell.json").write_text("{\"neu\": 1}\n", encoding="utf-8")
    bash(schritt("Commit und Push")["run"], daten, GIT_OHNE_EINSTELLUNGEN)
    assert git("log", "-1", "--format=%s", "main", cwd=entfernt) == "Lauf unbekannt (abgebrochen)"
