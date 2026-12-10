"""Auto player for Tokyo Ghoul: re Birth on BlueStacks.

Every loop it takes a screenshot, walks the rules (data/rules.json, then
data/modes/<mode>.json) from top to bottom, and acts on the first one whose
template is on screen. Rules whose template image is missing are skipped.

    python bot.py                                     story: the book and difficulty that are open
    python bot.py --book re --story-difficulty hard   story: Tokyo Ghoul:re on Hard
    python bot.py --wards 14:30 2:50:B                ward 14 x30 on A, then ward 2 x50 on B
    python bot.py --mode ward                         repeat the open Territory ward on A
    python bot.py --mode strike                       Strike: the highest ATK bonus ward, Soul Bonus x5, again and again
    python bot.py --mode strike --buy-souls --max-refills 5   ...and buy souls with 1 Kaku Gem, up to 5 times
    python bot.py --mode raid                         Raid: a raid target at random on difficulty C, until the souls run out
    python bot.py --mode raid --raid-difficulty A     ...on difficulty A (3 souls a run)
    python bot.py --mode raid --buy-souls             ...and buy 5 souls for 1 Kaku Gem when they run out
    python bot.py --mode scan                         open every ward, update the ones the game changed or added
    python bot.py --runs 30 --shutdown                stop after 30 quests, then turn the PC off
    python bot.py --wards 14:30 --break-every 12-25 --break-minutes 3-10 --pause-chance 10 --max-hours 3
                                                      ...like a person: longer waits now and then, breaks, at most 3 hours
    python bot.py --test                              show what it sees once, without tapping

Hotkeys while it runs:  F8 pause / resume,  F10 quit  (Ctrl+C also quits).
If BlueStacks' ADB setting is off, the bot clicks with the mouse and waits
whenever you are using the PC. Screens it does not recognise for a while are
saved to unknown/ so new buttons can be added with  python -m tgbot.capture.
"""
import argparse
import json
import os
import random
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

from . import paths
from .common import Finished, log, shutdown_pc
from .device import Device
from .notify import notify_stop
from . import pacing as pace
from .pacing import Pacing
from .raid import Raid
from .scan import Scan
from .story import BOOKS, Story
from .strike import Strike
from .vision import check, find_any, load_templates, looks, save_unknown
from .wards import DIFFICULTY_X, Wards

state = {"paused": False, "quit": False,
         "shutdown": False, "shutdown_delay": 60}  # the choice when the bot stops


def modes():
    return sorted(f[:-5] for f in os.listdir(paths.MODES) if f.endswith(".json"))


def set_paused(paused):
    """Pause or resume. The app follows these exact messages."""
    if state["paused"] != paused:
        state["paused"] = paused
        print("Paused. Press F8 or Resume to carry on." if paused else "Resumed.", flush=True)


def set_shutdown(on, delay=None):
    """Turn shutting the PC down when the bot stops on or off while it runs.

    main() reads this when the bot stops. It is never used for "quit" (you
    stopped it) or "setup_error" (you are at the PC, having just pressed Start).
    """
    delay = state["shutdown_delay"] if delay is None else int(delay)
    if on == state["shutdown"] and delay == state["shutdown_delay"]:
        return
    state["shutdown"], state["shutdown_delay"] = on, delay
    if on:
        print(f"The PC will shut down when the bot stops (in {delay} s).", flush=True)
    else:
        print("The PC will stay on when the bot stops.", flush=True)


def change_shutdown(words):
    """The app changed the choice: "shutdown on <delay>" turns it on (with the
    delay given, or the one in force) and "shutdown off" turns it off. Anything
    else, or a delay that is not a number, is ignored."""
    if words == ["off"]:
        set_shutdown(False)
    elif words[:1] == ["on"]:
        try:
            set_shutdown(True, words[1] if len(words) > 1 else None)
        except ValueError:
            pass


def setup_hotkeys():
    try:
        import keyboard
    except ImportError:
        print("(install the 'keyboard' package for F8/F10 hotkeys)")
        return

    keyboard.add_hotkey("f8", lambda: set_paused(not state["paused"]))
    keyboard.add_hotkey("f10", lambda: state.update(quit=True))


def listen_for_commands():
    """With --control: the app sends lines on stdin, such as "pause",
    "resume" or "shutdown on 60". Returns the thread that reads them."""
    def read():
        for line in sys.stdin:
            words = line.lower().split()
            if words[:1] in (["pause"], ["resume"]):
                set_paused(words[0] == "pause")
            elif words[:1] == ["toggle"]:
                set_paused(not state["paused"])
            elif words[:1] == ["shutdown"]:
                change_shutdown(words[1:])

    if sys.stdin is not None:
        thread = threading.Thread(target=read, daemon=True)
        thread.start()
        return thread


def load_rules(rules_path, mode):
    """Shared rules, then the mode's own from data/modes/<mode>.json."""
    with open(rules_path, encoding="utf-8") as f:
        cfg = json.load(f)
    with open(os.path.join(paths.MODES, mode + ".json"), encoding="utf-8") as f:
        cfg["rules"] = cfg["rules"] + json.load(f)["rules"]
    return cfg


# Image searches run side by side (OpenCV lets go of Python's lock while it
# searches), so a screen is read in about half the time. Four at a time: each
# search of a 1080x1920 screen takes about 100 MB while it runs (the tables
# OpenCV keeps for the score), so eight at once peaked the bot at 870 MB for a
# screen read in 470 ms, and four peak at 470 MB for 570 ms.
_searches = ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1))


def _search_key(spec):
    """What makes two searches the same: the image, where, and how sure."""
    if isinstance(spec, str):
        return spec, None, None
    region = spec.get("region")
    return spec["template"], spec.get("threshold"), tuple(region) if region else None


def match_rule(screen, rules, templates, default_thr, last_fired):
    """First rule that applies: (rule, name, (score, x, y)), "cooldown" if a
    rule that fired recently is still on screen, or None.

    Every search the rules need starts at once; the rules are then walked in
    order, each waiting only for its own searches, so the first rule in the
    list still wins."""
    rules = [rule for rule in rules if rule["template"] in templates]
    searches = {}
    for rule in rules:
        for spec in [rule] + rule.get("unless", []) + rule.get("requires", []):
            key = _search_key(spec)
            if key not in searches:
                searches[key] = _searches.submit(check, screen, templates, spec, default_thr)

    def seen(spec):
        return searches[_search_key(spec)].result()

    try:
        for rule in rules:
            name = rule.get("name", rule["template"])
            if time.time() - last_fired.get(name, 0) < rule.get("cooldown", 1.5):
                # Recently acted on this; still a known screen, so not stuck.
                if seen(rule):
                    return "cooldown"
                continue
            hit = seen(rule)
            if not hit:
                continue
            if any(seen(u) for u in rule.get("unless", [])):
                continue
            if any(not seen(r) for r in rule.get("requires", [])):
                continue
            return rule, name, hit
        return None
    finally:
        for search in searches.values():
            search.cancel()  # searches the answer did not need


def run(args):
    cfg = load_rules(args.rules, args.mode)
    templates = load_templates()
    rules = cfg["rules"]
    default_thr = cfg.get("threshold", 0.85)

    missing = sorted({r["template"] for r in rules if r["template"] not in templates})
    if missing:
        print(f"Templates not captured yet (rules skipped): {', '.join(missing)}")

    dev = Device(args.device, force_mouse=args.mouse)
    if not args.test and not dev.adb_input and (args.mode == "scan" or (args.mode == "ward" and args.wards)):
        # Mouse clicks cannot scroll: say so now, not with a crash on the first Incident list.
        raise SystemExit("The ward queue and Update wards scroll the Incident list, which needs ADB taps. "
                         "Turn on BlueStacks Settings > Advanced > Android Debug Bridge"
                         + (" and leave out --mouse." if args.mouse else "."))
    story = Story(templates, default_thr, args.book, args.story_difficulty)
    wards = Wards(templates, args.wards, args.difficulty, getattr(args, "auto_repeat", False))
    strike = Strike(templates, args.buy_souls, args.max_refills)
    raid = Raid(templates, args.buy_souls, args.max_refills, difficulty=args.raid_difficulty)
    scan = Scan(templates)
    if not args.test:
        setup_hotkeys()
        if args.control:
            listen_for_commands()
        if dev.adb_input:
            print("Taps go through ADB: your mouse stays free.")
        else:
            print("ADB taps are blocked, so the bot clicks with the mouse and waits while you use the PC.\n"
                  "Turn on BlueStacks Settings > Advanced > Android Debug Bridge to keep the mouse free.")
        if args.shutdown:
            print("The PC will shut down when the bot stops by itself or because of an error "
                  "(not when you press F10).")
        if describe_pace(args):
            print(describe_pace(args))
        print("Running. F8 = pause/resume, F10 or Ctrl+C = quit.", flush=True)
        {"story": story, "strike": strike, "raid": raid, "scan": scan}.get(args.mode, wards).announce()

    counts = {}
    state["started"] = True  # set-up went fine: errors from here on are mid-run
    try:
        return _loop(args, cfg, dev, rules, templates, story, wards, strike, counts, scan, raid)
    finally:
        if not args.test:
            print("Actions:", counts, flush=True)


def _last_quest(args, wards, cleared):
    """Whether `cleared` quests is all this session plays."""
    if args.runs and cleared >= args.runs:
        return True
    queue = getattr(wards, "queue", None) if args.mode == "ward" else None
    return bool(queue) and cleared >= wards.planned()


def _time_limit(args):
    hours = args.max_hours
    log(f"Played for {hours:g} hour{'' if hours == 1 else 's'}, the limit you set. Stopping.")
    return "time_limit"


def take_break(seconds):
    """Wait `seconds` without touching the game (F8 holds the clock, F10
    ends it). The app follows these exact messages."""
    minutes = max(1, round(seconds / 60))
    until = time.strftime("%H:%M", time.localtime(time.time() + seconds))
    log(f"Taking a break: {minutes} minute{'' if minutes == 1 else 's'}, until about {until}.")
    left = seconds
    while left > 0 and not state["quit"]:
        step = min(1.0, left)
        time.sleep(step)
        if not state["paused"]:
            left -= step
    if not state["quit"]:
        log("Break over.")


def _loop(args, cfg, dev, rules, templates, story, wards, strike, counts, scan=None, raid=None):
    raid = raid or Raid(templates)
    pacing = Pacing.from_args(args)
    spread = getattr(args, "tap_spread", None)
    spread = pace.TAP_SPREAD if spread is None else spread
    default_thr = cfg.get("threshold", 0.85)
    stuck_after = cfg.get("unknown_after_seconds", 45)
    give_up_after = cfg.get("give_up_after_minutes", 10) * 60
    last_fired = {}
    last_known = time.time()
    cleared = 0
    quest_running = False  # set by "begin_battle", so each quest is counted once
    unknown_since = None  # when the current run of unknown screens began
    shot_errors = 0
    # The same button tapped over and over means its tap does not move the
    # game on (e.g. a results screen that needs a tap somewhere else). Such a
    # screen still counts as known, so the unknown-screen limit never fires.
    max_repeats = cfg.get("max_repeats", 25)
    repeat_name, repeats = None, 0

    while not state["quit"]:
        tapped = False
        if state["paused"]:
            time.sleep(0.3)
            # Time spent paused does not count towards giving up.
            last_known, unknown_since = time.time(), None
            continue

        try:
            screen = dev.screenshot()
            shot_errors = 0
        except Exception as e:
            shot_errors += 1
            log(f"Screenshot failed ({e}), try {shot_errors}/10")
            if shot_errors >= 10:
                log("The emulator stopped answering. Stopping.")
                return "error"
            time.sleep(5)
            continue

        matched = match_rule(screen, rules, templates, default_thr, last_fired)

        if args.test:
            for rule in rules:
                hit = check(screen, templates, rule, default_thr) if rule["template"] in templates else None
                if hit:
                    print(f"  sees {rule.get('name', rule['template']):<22} score={hit[0]:.2f} at ({hit[1]},{hit[2]})")
            if matched and matched != "cooldown":
                print(f"Would act on: {matched[1]}")
                action = matched[0].get("action")
                if action in ("open_book", "next_episode"):
                    print("  " + story.describe(screen, matched[0]))
                elif action in ("ward_screen", "open_ward"):
                    print("  " + wards.describe(screen, action))
                elif action in ("strike_list", "strike_ward"):
                    print("  " + strike.describe(screen, action))
                elif action in ("raid_list", "raid_target") and raid:
                    print("  " + raid.describe(screen, action))
                elif action in ("scan_list", "scan_ward") and scan:
                    print("  " + scan.describe(screen, action))
            return "test"

        if matched == "cooldown":
            unknown_since = None
            last_known = time.time()
        elif matched:
            unknown_since = None
            rule, name, (score, x, y) = matched
            label = name
            last_known = time.time()
            if rule.get("starts_stage") and args.runs and cleared >= args.runs:
                log(f"Cleared {cleared} quest(s), reached --runs {args.runs}.")
                return "runs"
            if rule.get("stop"):
                log(f"{name}: {rule.get('message', 'stop rule hit')}")
                save_unknown(screen)
                return "stop_rule"

            # Actions decide where to tap themselves; each returns how to
            # change the rule: {"tap_at", "tap", "label", "name"}.
            actions = {
                "open_book": lambda: story.open_book(rule),
                "next_episode": lambda: story.next_episode(screen),
                "ward_screen": lambda: wards.ward_screen(screen, cleared),
                "open_ward": lambda: wards.open_ward(dev, cleared),
                "begin_battle": lambda: wards.begin_battle(screen, cleared) if args.mode == "ward" else {},
                "strike_list": lambda: strike.strike_list(screen),
                "strike_ward": lambda: strike.strike_ward(screen),
                "recover_souls": lambda: raid.recover_souls() if args.mode == "raid" else strike.recover_souls(),
                "confirm_soul_recovery": lambda: (raid.confirm_soul_recovery(screen) if args.mode == "raid"
                                                  else strike.confirm_soul_recovery(screen)),
                "raid_list": lambda: raid.raid_list(screen, dev),
                "raid_target": lambda: raid.raid_target(screen),
                "scan_list": lambda: scan.scan_list(dev),
                "scan_ward": lambda: scan.scan_ward(screen),
            }
            action = rule.get("action")
            if action == "battle" and wards is not None and args.mode == "ward" and wards.in_block:
                # The block's counter ("N/10"): the runs before N are done, and
                # run N is counted by its results, unless they were already seen.
                counted = wards.autorepeat_battle(screen, cleared)
                if counted != cleared:
                    cleared = counted
                    log(f"Quests cleared this session: {cleared}")
                    wards.cleared(cleared, args.runs)
                if wards.block_run is not None:
                    quest_running = cleared < wards.block + wards.block_run
            if action == "autorepeat_done":
                if wards is not None and args.mode == "ward":
                    counted = wards.autorepeat_done(cleared)
                    if counted != cleared:
                        cleared = counted
                        quest_running = False
                        log(f"Quests cleared this session: {cleared}")
                        wards.cleared(cleared, args.runs)
                        # The block is over and the game waits on its Summary: the
                        # block counts as one toward a break, and the break or the
                        # time limit comes here, before Next.
                        last = _last_quest(args, wards, cleared)
                        if pacing.time_up() and not last:
                            return _time_limit(args)
                        rest = pacing.cleared(last=last)
                        if rest:
                            take_break(rest)
                            last_known, unknown_since = time.time(), None
                # Next is on the right of the summary's first page and in the
                # centre of the second: tap it where it is, or wait for it.
                found = find_any(screen, looks(templates, "next_red"), default_thr)
                rule = dict(rule, tap_at=found[1:]) if found else dict(rule, tap=False)
            if action in actions:
                try:
                    change = actions[action]()
                except Finished as done:
                    return done.reason
                label = change.get("label", label)
                name = change.get("name", name)
                rule = dict(rule, **{k: v for k, v in change.items() if k in ("tap_at", "tap")})

            if rule.get("tap", True):
                repeats = repeats + 1 if name == repeat_name else 1
                repeat_name = name
                if repeats > max_repeats:
                    log(f"Tapped {label} {max_repeats} times in a row and the screen did not change. Stopping.")
                    save_unknown(screen)
                    return "stuck"
                if "tap_at" in rule:
                    x, y = rule["tap_at"]
                jitter = rule.get("jitter", spread)
                dev.tap(x + random.randint(-jitter, jitter), y + random.randint(-jitter, jitter))
                tapped = True
                log(f"{label} (score {score:.2f})")
            else:
                repeat_name, repeats = None, 0  # e.g. in battle: the game moved on
            story.rule_fired(name)
            last_fired[name] = time.time()
            counts[name] = counts.get(name, 0) + 1
            if rule.get("starts_quest"):
                quest_running = True
            may_count = getattr(wards, "may_count", lambda _: True)(cleared)  # a block counts 10 at most
            if rule.get("counts_as_clear") and quest_running and may_count:
                quest_running = False
                cleared += 1
                log(f"Quests cleared this session: {cleared}")
                {"story": story, "strike": strike, "raid": raid}.get(args.mode, wards).cleared(cleared, args.runs)
                in_block = getattr(wards, "in_block", False)  # the game plays on by itself: no break
                if pacing.time_up() and not in_block and not _last_quest(args, wards, cleared):
                    return _time_limit(args)
                rest = 0 if in_block else pacing.cleared(last=_last_quest(args, wards, cleared))
                if rest:
                    take_break(rest)
                    last_known, unknown_since = time.time(), None  # a break is not being stuck
                    continue
        elif time.time() - last_known > stuck_after:
            unknown_since = unknown_since or last_known
            if time.time() - unknown_since > give_up_after:
                log(f"Stuck on unknown screens for {give_up_after // 60} minutes. Stopping.")
                save_unknown(screen)
                return "stuck"
            path = save_unknown(screen)
            log(f"Unknown screen for {stuck_after}s, saved {os.path.relpath(path, paths.ROOT)}")
            idle = cfg.get("idle_tap")
            if idle:
                dev.tap(*idle)
                tapped = True
                log(f"idle tap at {tuple(idle)}")
            last_known = time.time()

        # After a tap, give the game time to react. Otherwise look again
        # soon, so a button is tapped shortly after it shows.
        if tapped:
            time.sleep(cfg.get("interval", 1.0) + random.uniform(0, 0.3) + pacing.extra_wait())
        else:
            time.sleep(cfg.get("poll_interval", 0.2))

    return "quit"


def _range(text):
    try:
        return pace.parse_range(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e))


def describe_pace(args):
    """What the human-like options ask for, for the start of the log (or "")."""
    parts = []
    if getattr(args, "pause_chance", 0):
        parts.append(f"{args.pause_chance}% of taps wait up to {args.pause_max} s longer")
    if getattr(args, "break_every", None) and getattr(args, "break_minutes", None):
        (q1, q2), (m1, m2) = args.break_every, args.break_minutes
        parts.append(f"a {m1}-{m2} minute break every {q1}-{q2} quests")
    if getattr(args, "tap_spread", None) is not None:
        parts.append(f"taps up to {args.tap_spread} px from a button's centre")
    if getattr(args, "max_hours", 0):
        parts.append(f"stop after {args.max_hours:g} h")
    return "Human-like: " + ", ".join(parts) + "." if parts else ""


def main(argv=None):
    p = argparse.ArgumentParser(prog="bot.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", default="story", choices=modes(),
                   help="what to play: story (default), ward, strike or raid; scan reads every ward and "
                        "updates the ones the game changed or added")
    p.add_argument("--wards", nargs="+", metavar="WARD:RUNS[:DIFF]",
                   help="ward queue, e.g. --wards 14:30 2:50:B  (ward 14 thirty times, then ward 2 "
                        "fifty times on B); implies --mode ward")
    p.add_argument("--book", choices=list(BOOKS),
                   help="story book: tg (Tokyo Ghoul), root-a (Tokyo Ghoul √A) or re (Tokyo Ghoul:re); "
                        "default: the one that is open")
    p.add_argument("--story-difficulty", choices=["normal", "hard", "hell"],
                   help="story difficulty; default: the one that is selected")
    p.add_argument("--difficulty", default="A", choices=sorted(DIFFICULTY_X),
                   help="ward difficulty when --wards does not give one (default A)")
    p.add_argument("--auto-repeat", action="store_true",
                   help="ward queue: when 10 or more runs of a ward are left, turn on the game's AutoRepeat "
                        "and let it play 10 at a time; fewer are played one by one")
    p.add_argument("--raid-difficulty", default="C", type=str.upper, choices=["C", "B", "A"],
                   help="raid: the difficulty to play, C (1 soul a run, default), B (2) or A (3)")
    p.add_argument("--buy-souls", action="store_true",
                   help="strike or raid: when the souls run out, buy 5 for 1 Kaku Gem (only at that price) "
                        "instead of stopping")
    p.add_argument("--max-refills", type=int, default=0,
                   help="strike or raid with --buy-souls: buy souls at most this many times (0 = no limit)")
    p.add_argument("--runs", type=int, default=0, help="stop after this many cleared quests (0 = no limit)")
    p.add_argument("--shutdown", action="store_true",
                   help="shut the PC down when the bot stops by itself (runs reached, story caught up, "
                        "stuck, emulator gone, or an error); not when you quit with F10 / Ctrl+C")
    p.add_argument("--shutdown-delay", type=int, default=60,
                   help="seconds before the shutdown, to give you time to cancel (default 60)")
    p.add_argument("--pause-chance", type=int, default=0, metavar="PERCENT",
                   help="like a person: this share of taps waits longer (0-100, default 0)")
    p.add_argument("--pause-max", type=int, default=3, metavar="SECONDS",
                   help="with --pause-chance: wait 0.5 s up to this many seconds more (default 3)")
    p.add_argument("--break-every", type=_range, metavar="QUESTS",
                   help="like a person: take a break after this many cleared quests, e.g. 12-25 "
                        "(drawn again each time); needs --break-minutes")
    p.add_argument("--break-minutes", type=_range, metavar="MINUTES",
                   help="with --break-every: how long a break lasts, e.g. 3-10")
    p.add_argument("--tap-spread", type=int, choices=range(0, pace.MAX_TAP_SPREAD + 1), metavar="PIXELS",
                   help=f"taps land up to this far from a button's centre (0-{pace.MAX_TAP_SPREAD}, "
                        f"default {pace.TAP_SPREAD})")
    p.add_argument("--max-hours", type=float, default=0, metavar="HOURS",
                   help="stop after playing this long, once the quest in play is cleared (0 = no limit)")
    p.add_argument("--control", action="store_true",
                   help="read pause / resume commands from stdin (used by the app)")
    p.add_argument("--no-notify", action="store_true",
                   help="no Windows notification when the bot stops by itself or because of an error")
    p.add_argument("--test", action="store_true", help="only report what it sees, do not click")
    p.add_argument("--mouse", action="store_true", help="always click with the mouse, even if ADB taps work")
    p.add_argument("--device", help="BlueStacks adb address (default: the BlueStacks the game is open in)")
    p.add_argument("--rules", default=paths.RULES, help="shared rules file")
    try:
        args = p.parse_args(argv)
    except SystemExit as e:
        if e.code:  # bad arguments: tell the app why, so it does not count it as a crash
            print("Stopped (setup_error).", flush=True)
        raise
    if args.wards:
        args.mode = "ward"
    # Book names such as "Tokyo Ghoul √A" do not fit the old Windows code page;
    # write UTF-8 (the console shows it fine, and the app reads UTF-8).
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    detail = ""
    state["started"] = False
    # The flags are the choice at Start; the app can change it while it runs.
    state["shutdown"], state["shutdown_delay"] = args.shutdown, args.shutdown_delay
    try:
        reason = run(args)
    except KeyboardInterrupt:
        reason = "quit"
    except SystemExit as e:  # a problem found by the bot, e.g. adb cannot reach BlueStacks
        if e.code in (None, 0):
            print("Stopped (quit).", flush=True)
            raise
        detail = str(e.code)
        log(f"Error: {detail}")
        reason = "crash"
    except Exception as e:  # any other error: still notify, and shut down if asked
        traceback.print_exc(file=sys.stdout)
        detail = f"{type(e).__name__}: {e}"
        log(f"Error: {detail}")
        reason = "crash"
    if reason == "crash" and not state.get("started"):
        # It never got going (BlueStacks not open, bad settings, ...): you
        # are at the PC having just pressed Start, so notify but do not shut down.
        reason = "setup_error"
    print(f"Stopped ({reason}).", flush=True)
    if reason in ("quit", "test"):
        return
    # Start the shutdown first: it returns at once, while the notification can
    # take a few seconds, and the shutdown must not depend on it.
    shutting = state["shutdown"] and reason != "setup_error" and shutdown_pc(state["shutdown_delay"])
    if not args.no_notify:
        notify_stop(reason, detail, state["shutdown_delay"] if shutting else None)
    if reason in ("crash", "setup_error"):
        sys.exit(1)


if __name__ == "__main__":
    main()
