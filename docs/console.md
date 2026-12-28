# The console

Works with [Swiss](https://github.com/emukidid/swiss-gc) on its menu and a network adapter that libogc2 supports, such as an ETH2SP1, ENC28J60 module, or Nintendo's own adapter. The program is sent to Swiss, starts, and calls the Mac back for logs, pictures, input and profiles. When a run ends, the console returns to Swiss.

## Without a modchip

A save game exploit is enough: gcdev only needs Swiss on its menu. With the SD card adapter fitted, the chain is Melee, then [gekkoboot](https://github.com/redolution/gekkoboot) from the memory card, then Swiss from the SD card.

1. On the memory card: the exploit save for your exact version of the disc, and gekkoboot as `boot.dol`.
2. On the SD card in the adapter: Swiss as `ipl.dol`, in the top folder.
3. Start Melee and set off the exploit. Swiss appears, with its settings open the first time.
4. Choose **Save & Exit** once (press B, left, A), so it does not ask again. The network starts by itself with WIZnet (ETH2SP1) and ENC28J60 adapters. With Nintendo's own adapter, first set *Init network at startup* to Yes on page 4.

You do this once per power-on, not once per run. Swiss leaves a small loader in memory, and when a program exits it starts the first of `autoexec.dol`, `boot.dol`, `boot2.dol` and `ipl.dol` that it finds on an SD card. **So Swiss must be on the SD card under one of those names.** If Swiss itself was started from the memory card and there is no SD card, every run ends in a trip through Melee. Both were checked in the boot rehearsal below, with the real gekkoboot and Swiss in Dolphin; on a console they are still untried.

| How the program ends | What happens |
|---|---|
| It exits, or gcdev ends the run | Swiss comes back |
| It crashes | The crash is reported, then Swiss comes back |
| It is stuck in a loop | `gcdev` can still end it, and Swiss comes back |
| It stops everything, interrupts too | Power off, then Melee again |

A memory card file from `gcdev release` can take gekkoboot's place to start your own program directly.

## First run

1. Connect the adapter to the same network as the Mac. Start Swiss.
2. Find the console's address in Swiss, under the info page. Reserve it in your router, so it stays the same.
3. `gcdev hw set ADDRESS`, then `gcdev hw check`. Port 4299 on the console must answer.
4. `cd examples/selftest && gcdev flow controls --console`
5. `gcdev test --console`, then `cd ../.. && gcdev limits --console`

Or let `gcdev hw checklist` in `examples/selftest` lead you through all of it.

The Mac must accept connections on port 4300. macOS may ask once whether Python may accept incoming connections: allow it.

## Rehearse the first session

`gcdev hw rehearse` plays the chain after the exploit in Dolphin: gekkoboot starts Swiss from an SD card, Swiss receives six programs over a private network, and has to come back after each. It takes about 2 minutes on one power-on, and says nothing about real adapters, cables, timing or the exploit.

It needs both programs once, and keeps them:

```bash
tools/build-gekkoboot.sh PATH-TO-GEKKOBOOT-SOURCE gekkoboot.dol
```

```bash
gcdev hw rehearse --loader gekkoboot.dol --swiss swiss.dol
```

`swiss.dol` is the packed file from a Swiss release or your own build, the same one that goes on the card as `ipl.dol`. The private network lives in `gcdev/lan.py`. It connects the console to this Mac only, with no root rights and no way to the internet.

This needs the patched Dolphin that `gcdev setup-dolphin` builds. The fixes are commits in [our fork](https://github.com/PorpoiseGC/dolphin), each with its reason.

## Checklists

Some things need eyes on a TV. List them in `gcdev.toml`:

```toml
checklist = [
  "The picture is steady on the TV",
  { say = "Every test passes", run = "gcdev test --console", needed = true },
]
```

`gcdev hw checklist` asks one step at a time and runs the commands itself. A `needed` step that fails ends the round. Run it again to go on where you stopped; a new commit starts afresh. The answers go to `hardware/DATE-COMMIT.md` with the equipment. Commit that file.

## When it goes wrong

| What you see | Try |
|---|---|
| No answer from Swiss | Is it on its menu? Is the address right? `ping ADDRESS` |
| Sent, but never connected back | The macOS firewall, or the program stopped before `gc_init()`. Watch the TV |
| Works, then drops (W5500 adapters such as ETH2SP1) | In Swiss, set *WIZnet W5500 Speed* to 16MHz and restart the console. Swiss passes this on to the programs it starts |
| Hangs as it starts | Swiss had a report of this when the network is already running at launch. Power off and on, and note what was on screen |

`--rehearse` runs the same path with Dolphin in place of the console and a stand-in for Swiss, which is quicker than the full rehearsal above. If that works and the console does not, the problem is the hardware, the network or Swiss.

## How it talks

The Mac sends the program with the wiiload protocol, version 5, and writes `host=ADDRESS:PORT` into the program's settings. The program connects there and sends its output as text. Lines starting with `@gc` are for the tool:

| From the program | Meaning |
|---|---|
| `hello`, `pad`, `mark NAME`, `done COUNT FAILED` | started; controller found; named moment; end of a self-test |
| `check ok\|FAIL FILE:LINE MESSAGE` | one check |
| `v ADDRESS VALUE` | a watched variable changed |
| `crash EXCEPTION PC LR ADDRESS FRAMES…` | all hexadecimal |
| `shot W H`, then W×H×2 bytes | picture in YUYV |
| `where PC` | where the program is, for finding hangs |
| `perf begin` … `perf end` | a profile |

| To the program | |
|---|---|
| `held BITS`, `stick X Y`, `cstick X Y`, `triggers L R` | controller, added to the real one |
| `watch ADDRESS`, `shot`, `where`, `quit` | |

There is no password. Anyone on the network who can reach Swiss can start programs on the console, which is how Swiss works; keep it on a network you trust.
