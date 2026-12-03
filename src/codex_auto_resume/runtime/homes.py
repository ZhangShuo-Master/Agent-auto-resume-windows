"""The Codex homes a watcher holds beside the default one (v0.6.15-beta), each recovered by an engine of its own.

The default home is the watcher's as it always was: locked at the start (runtime/loop.py), its engine built
by `App.engine` with the edition's plug. Up to three more are named in Settings (homes.py), and each one this
watcher can lock gets a `HomeRun` of its own: a reader of that home (LocalSource), a backend whose CODEX_HOME is
that home (one codex.exe for all - the one the default home's discovery found), a HomeLock on it - its path and
its folder's identity, held for the run's life - and an Engine with:

* the NULL plug: the advanced edition acts on the default home only, so no capability is asked about,
  pays for or sends to another home's record (R18);
* the watcher's one dispatch lock: no two sends at once, in any home;
* the home's key: its records carry it, its ids are derived with it (domain/ids.py), and it sees, claims and
  watches its own home's records alone (Store.records_in(..., home_key)).

A home whose lock is busy, whose folder cannot be read, or that is the same folder as one already watched is not
watched at all - no reader, no detection, no record - and is tried again every RETRY_SECONDS. A home taken out of
Settings has every record waiting in it cancelled, final (home_removed), and its run kept - reader, backend, lock
and watch, detecting and sending nothing (`Engine.retiring`) - until none of its records may still be in Codex's
queue; only then is its lock let go (R10, R11). A record of a home no Settings name, met at the start, is
cancelled the same way.

Whatever goes wrong with another home costs that home alone: the default home's tick has already run.
"""
from __future__ import annotations

import time
from pathlib import Path

from .. import antigravity, antigravity_homes, homes as configured, machine
from ..domain.vocabulary import HomeState
from ..windows import AdapterError, HomeLock

# How often a home that could not be watched is tried again, and how often a watched one is asked whether the
# ChatGPT app runs on it.
RETRY_SECONDS = 600
REMOVED = "home_removed"


class _CompositeActivityEngine:
    """Aggregate activity() checks across all active provider engines for AfterWork gating."""

    def __init__(self, engines):
        self._engines = tuple(engines)
        self.options = getattr(self._engines[0], "options", {})

    def activity(self, threads=()):
        running = 0
        queued = 0
        for engine in self._engines:
            res = engine.activity(threads)
            if not isinstance(res, dict) or res.get("history") is None:
                return {"history": None, "running": None, "queued": None}
            if res.get("history") is False:
                return {"history": False, "running": None, "queued": None}
            r = res.get("running")
            q = res.get("queued")
            if type(r) is not int or type(q) is not int:
                return {"history": None, "running": None, "queued": None}
            running += r
            queued += q
        return {"history": True, "running": running, "queued": queued}


class HomeRun:
    """One extra home this watcher holds: what reads it, what sends to it, its lock and its engine."""

    def __init__(self, key, path, alias, lock, source, backend, engine, *, provider="codex"):
        self.key, self.path, self.alias = key, path, alias
        self.lock, self.source, self.backend, self.engine = lock, source, backend, engine
        self.provider = provider
        self.retiring = False
        self.other_home = False
        self.asked_at = float("-inf")

    def close(self):
        try:
            self.lock.__exit__(None, None, None)
        except Exception:
            pass


class Homes:
    """Every extra Codex home and discovered Antigravity home of one watcher."""

    def __init__(self, app, *, clock=time.monotonic):
        self.app, self.clock = app, clock
        self.runs = {}            # key -> HomeRun
        self.states = {}          # key -> HomeState of a configured Codex home not watched now
        self._tried = {}          # key -> when it was last tried
        self._swept = False
        self._exe = None
        self._agy_exe = None
        self._ag_had_disable = False

    # ------------------------------------------------------------------ what Settings name
    def codex_enabled(self) -> bool:
        return bool((self.app.settings or {}).get("codex_enabled", True))

    def configured(self) -> dict:
        """key -> (path, alias) for each Codex home Settings name beside the default."""
        if not self.codex_enabled():
            return {}
        entries = configured.coerce((self.app.settings or {}).get(configured.FIELD, []), [])
        found = {}
        for entry in entries:
            try:
                found[configured.key(entry["path"])] = (Path(entry["path"]), entry["alias"])
            except (OSError, ValueError, RuntimeError):
                continue
        return found

    def _supports_antigravity(self) -> bool:
        return (
            callable(getattr(self.app, "antigravity_source", None))
            and callable(getattr(self.app, "antigravity_backend", None))
            and callable(getattr(self.app, "antigravity_engine", None))
        )

    def antigravity_enabled(self) -> bool:
        return bool((self.app.settings or {}).get("antigravity_enabled", True))

    def configured_antigravity(self) -> dict:
        """key -> (path, alias) for each custom Antigravity home Settings name."""
        if not self._supports_antigravity() or not self.antigravity_enabled():
            return {}
        entries = antigravity_homes.coerce((self.app.settings or {}).get(antigravity_homes.FIELD, []), [])
        found = {}
        for entry in entries:
            try:
                found[configured.key(entry["path"])] = (Path(entry["path"]), entry["alias"])
            except (OSError, ValueError, RuntimeError):
                continue
        return found

    def discovered_antigravity(self) -> dict:
        """key -> (path, alias) for each auto-discovered + custom Antigravity home when enabled."""
        if not self._supports_antigravity() or not self.antigravity_enabled():
            return {}
        found = {}
        if bool((self.app.settings or {}).get(antigravity_homes.AUTO_DISCOVER, True)):
            for path, alias in antigravity.discover_homes(
                explicit_root=getattr(self.app, "_antigravity_root", None),
                codex_home_overridden=getattr(self.app, "_explicit_codex_home", False),
            ):
                try:
                    found[configured.key(str(path))] = (path, alias)
                except (OSError, ValueError, RuntimeError):
                    continue
        for key, pair in self.configured_antigravity().items():
            found.setdefault(key, pair)
        return found

    # ------------------------------------------------------------------ once a tick
    def sync(self, store) -> None:
        """Bring the runs in line with Settings and discovered Antigravity homes."""
        wanted = self.configured()
        ag_enabled = self.antigravity_enabled()
        wanted_ag = self.discovered_antigravity()
        all_wanted = {**wanted, **wanted_ag}
        now = self.clock()
        named = {configured.as_written(path) for path, _alias in wanted.values()}
        if not self._swept:
            orphans = [key for key in store.home_keys() if key not in all_wanted]
            # Wait for any missing network Codex home before sweeping; also only cancel Antigravity orphans
            # when Antigravity is deliberately disabled (so a temporary unmounted folder isn't cancelled).
            if not orphans or not any(configured.problem(path) == configured.MISSING for path, _ in wanted.values()):
                self._swept = True
                if not ag_enabled or not self._supports_antigravity():
                    for key in orphans:
                        store.cancel_home(key, time.time(), REMOVED)
                else:
                    ag_candidates = set()
                    if bool((self.app.settings or {}).get(antigravity_homes.AUTO_DISCOVER, True)):
                        ag_candidates = {
                            configured.key(str(p)) for p, _ in antigravity.paths.potential_homes(
                                explicit_root=getattr(self.app, "_antigravity_root", None),
                                codex_home_overridden=getattr(self.app, "_explicit_codex_home", False),
                            )
                        }
                        if getattr(self.app, "_antigravity_root", None):
                            try:
                                ag_candidates.add(configured.key(str(self.app._antigravity_root)))
                            except (OSError, ValueError, RuntimeError):
                                pass
                    ag_candidates |= set(self.configured_antigravity())
                    for key in orphans:
                        if key not in wanted and key not in ag_candidates:
                            store.cancel_home(key, time.time(), REMOVED)
        auto_ag_candidates = set()
        if ag_enabled and bool((self.app.settings or {}).get(antigravity_homes.AUTO_DISCOVER, True)):
            auto_ag_candidates = {
                configured.key(str(p)) for p, _ in antigravity.paths.potential_homes(
                    explicit_root=getattr(self.app, "_antigravity_root", None),
                    codex_home_overridden=getattr(self.app, "_explicit_codex_home", False),
                )
            }
            if getattr(self.app, "_antigravity_root", None):
                try:
                    auto_ag_candidates.add(configured.key(str(self.app._antigravity_root)))
                except (OSError, ValueError, RuntimeError):
                    pass
        for key, run in list(self.runs.items()):
            if run.provider == "codex":
                if not self.codex_enabled() and not run.retiring:
                    run.retiring = run.engine.retiring = True
                    continue
                if key not in wanted and not run.retiring and configured.as_written(run.path) in named:
                    continue
                if key not in wanted and not run.retiring:
                    run.retiring = run.engine.retiring = True
                    cancelled = store.cancel_home(key, time.time(), REMOVED)
                    self.app.logger.info("a Codex home was removed from Settings; %d waiting recover%s cancelled, "
                                         "and it is watched until what was sent there settles",
                                         cancelled, "y" if cancelled == 1 else "ies")
                elif key in wanted and run.retiring:
                    run.retiring = run.engine.retiring = False
            else:
                if not ag_enabled and not run.retiring:
                    run.retiring = run.engine.retiring = True
                    cancelled = store.cancel_home(key, time.time(), REMOVED)
                    self.app.logger.info("Antigravity monitoring was disabled; %d waiting recover%s cancelled",
                                         cancelled, "y" if cancelled == 1 else "ies")
                elif ag_enabled and key not in wanted_ag and not run.retiring:
                    run.retiring = run.engine.retiring = True
                    if key not in auto_ag_candidates:
                        cancelled = store.cancel_home(key, time.time(), REMOVED)
                        self.app.logger.info("an Antigravity home was removed from Settings; %d waiting recover%s cancelled",
                                             cancelled, "y" if cancelled == 1 else "ies")
                elif ag_enabled and key in wanted_ag and run.retiring:
                    run.retiring = run.engine.retiring = False
            if run.retiring and not any(machine.may_be_queued(row["state"], row["queue_id"])
                                        for row in store.records_in(machine.WATCHED, home_key=key)):
                run.close()
                del self.runs[key]
                self.app.logger.info("a removed %s home has nothing in flight any more; its lock is let go",
                                     run.provider)
        exe = self._codex_exe()
        if exe is not None and exe != self._exe:
            self._exe = exe
            for run in self.runs.values():
                if run.provider == "codex":
                    run.backend = self.app.home_backend(run.path, exe)
                    run.engine = self._engine(store, run)
        agy_exe = None
        if self._supports_antigravity() and (
            ag_enabled or any(run.provider == "antigravity" for run in self.runs.values())
        ):
            agy_exe = antigravity.discover_agy_exe((self.app.settings or {}).get("agy_exe"))
            if agy_exe != self._agy_exe:
                self._agy_exe = agy_exe
                for run in self.runs.values():
                    if run.provider == "antigravity":
                        run.backend = self.app.antigravity_backend(run.path, run.source, agy_exe)
                        run.engine = self._ag_engine(store, run)
        for key, (path, alias) in wanted.items():
            run = self.runs.get(key)
            if run is not None:
                run.alias = alias
                if now - run.asked_at >= RETRY_SECONDS:
                    run.asked_at = now
                    run.other_home = self._other_home(run)
                continue
            if key in self._tried and now - self._tried[key] < RETRY_SECONDS:
                continue
            self._tried[key] = now
            self.states[key] = self._start(store, key, path, alias, exe)
        for key, (path, alias) in wanted_ag.items():
            run = self.runs.get(key)
            if run is not None:
                run.alias = alias
                continue
            if key in self._tried and now - self._tried[key] < RETRY_SECONDS:
                continue
            self._tried[key] = now
            self._start_antigravity(store, key, path, alias, agy_exe)
        for key in list(self.states):
            if key not in wanted:
                del self.states[key]

    def _codex_exe(self):
        try:
            return self.app.backend().codex_exe
        except Exception:
            return None

    def _start(self, store, key, path, alias, exe) -> HomeState:
        """Watch one Codex home, or say why it is not watched."""
        if exe is None or configured.problem(path) is not None:
            return HomeState.UNAVAILABLE
        default_lock = getattr(self.app, "_home_lock", None)
        taken = {getattr(default_lock, "identity", None)} | {run.lock.identity for run in self.runs.values()}
        if key == configured.key(self.app.codex_home):
            return HomeState.DUPLICATE
        lock = self.app.extra_home_lock(path)
        try:
            lock.__enter__()
        except AdapterError as exc:
            return HomeState.LOCK_BUSY if str(exc) == "home_lock_busy" else HomeState.UNAVAILABLE
        if lock.identity in taken:
            lock.__exit__(None, None, None)
            return HomeState.DUPLICATE
        try:
            backend = self.app.home_backend(path, exe)
            run = HomeRun(key, path, alias, lock, self.app.home_source(path), backend, None, provider="codex")
            run.engine = self._engine(store, run)
        except Exception:
            lock.__exit__(None, None, None)
            raise
        self.runs[key] = run
        self.states.pop(key, None)
        self.app.logger.info("another Codex home is watched beside the default one")
        return HomeState.WATCHED

    def _start_antigravity(self, store, key, path, alias, agy_exe) -> HomeState:
        """Watch one Antigravity home beside Codex."""
        if not path.is_dir():
            return HomeState.UNAVAILABLE
        default_lock = getattr(self.app, "_home_lock", None)
        taken = {getattr(default_lock, "identity", None)} | {run.lock.identity for run in self.runs.values()}
        lock = self.app.extra_home_lock(path)
        try:
            lock.__enter__()
        except AdapterError as exc:
            return HomeState.LOCK_BUSY if str(exc) == "home_lock_busy" else HomeState.UNAVAILABLE
        if lock.identity in taken:
            lock.__exit__(None, None, None)
            return HomeState.DUPLICATE
        try:
            source = self.app.antigravity_source(path)
            backend = self.app.antigravity_backend(path, source, agy_exe)
            run = HomeRun(key, path, alias, lock, source, backend, None, provider="antigravity")
            run.engine = self._ag_engine(store, run)
        except Exception:
            lock.__exit__(None, None, None)
            raise
        self.runs[key] = run
        self.app.logger.info("Antigravity home (%s) is watched", alias)
        return HomeState.WATCHED

    def _engine(self, store, run):
        engine = self.app.home_engine(store, run.source, run.backend, run.key, lambda: run.lock.held)
        engine.retiring = run.retiring
        return engine

    def _ag_engine(self, store, run):
        engine = self.app.antigravity_engine(store, run.source, run.backend, run.key, lambda: run.lock.held)
        engine.retiring = run.retiring
        return engine

    def has_active_antigravity(self) -> bool:
        return any(run.provider == "antigravity" and not run.retiring for run in self.runs.values())

    def first_active_engine(self):
        for run in self.runs.values():
            if not run.retiring and run.engine is not None:
                return run.engine
        return None

    def afterwork_engine(self, primary_engine=None):
        """Return an engine view aggregating activity across every active home for AfterWork."""
        engines = []
        if primary_engine is not None:
            engines.append(primary_engine)
        for run in self.runs.values():
            if not run.retiring and run.engine is not None:
                engines.append(run.engine)
        if not engines:
            return None
        if len(engines) == 1:
            return engines[0]
        return _CompositeActivityEngine(engines)

    def last_antigravity_usage(self):
        for run in self.runs.values():
            if run.provider == "antigravity" and run.engine is not None:
                reading = run.engine.last_usage()
                if reading is not None:
                    return reading
        return None

    def clear_caches_after_sleep(self) -> None:
        for run in self.runs.values():
            if run.engine is not None:
                run.engine._usage_cache = None
                run.engine._loaded_cache.clear()

    def _other_home(self, run) -> bool:
        """Whether the ChatGPT app runs, but not on this home: its server holds this home's state open, or it
        is on another one (codex/pairing.py `require_holder`). Asked every RETRY_SECONDS, for Settings' words."""
        try:
            return bool(self.app.backend().app_identity()) and not run.backend.app_identity()
        except Exception:
            return False

    def tick(self) -> None:
        for run in list(self.runs.values()):
            try:
                run.engine.tick()
            except Exception:
                self.app._record_failure(f"tick of {run.provider} home")

    def watch_needed(self) -> bool:
        return any(run.engine.watch_needed() for run in self.runs.values())

    def watch(self) -> None:
        for run in list(self.runs.values()):
            try:
                run.engine.watch()
            except Exception:
                self.app._record_failure(f"watch of {run.provider} home")

    def apply_policy(self, values, managed) -> None:
        for run in self.runs.values():
            run.engine.apply_policy(values, managed)

    def heartbeat(self):
        """What the heartbeat keeps of each Codex home (store/watcher.py MAX_HOMES=4): None with default alone."""
        listed = [{"key": "", "state": HomeState.WATCHED.value}]
        for key in self.configured():
            run = self.runs.get(key)
            state = (self.states.get(key, HomeState.UNAVAILABLE) if run is None
                     else HomeState.RETIRING if run.retiring
                     else HomeState.OTHER_HOME if run.other_home else HomeState.WATCHED)
            listed.append({"key": key, "state": str(state)})
        for key, run in self.runs.items():
            if run.provider == "codex" and run.retiring and all(entry["key"] != key for entry in listed):
                listed.append({"key": key, "state": HomeState.RETIRING.value})
        return listed[:4] if len(listed) > 1 else None

    def close(self) -> None:
        for run in self.runs.values():
            run.close()
        self.runs.clear()
