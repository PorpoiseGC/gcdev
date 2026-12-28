# The console

Works with Swiss on its menu and a network adapter that libogc2 supports, such as an ETH2SP1, ENC28J60 module, or Nintendo's own adapter. The program is sent to Swiss, starts, and calls the Mac back for logs, pictures, input and profiles. When a run ends, the console returns to Swiss.

## First run

1. Connect the adapter to the same network as the Mac. Start Swiss.
2. Find the console's address in Swiss, under the info page. Reserve it in your router, so it stays the same.
3. `gcdev hw set ADDRESS`, then `gcdev hw check`. Port 4299 on the console must answer.
4. `cd examples/selftest && gcdev flow controls --console`
5. `gcdev test --console`, then `cd ../.. && gcdev limits --console`

The Mac must accept connections on port 4300. macOS may ask once whether Python may accept incoming connections: allow it.

## When it goes wrong

| What you see | Try |
|---|---|
| No answer from Swiss | Is it on its menu? Is the address right? `ping ADDRESS` |
| Sent, but never connected back | The macOS firewall, or the program stopped before `gc_init()`. Watch the TV |
| Works, then drops (W5500 adapters such as ETH2SP1) | In Swiss, set *WIZnet W5500 Speed* to 16MHz and restart the console. Swiss passes this on to the programs it starts |
| Hangs as it starts | Swiss had a report of this when the network is already running at launch. Power off and on, and note what was on screen |

`--rehearse` runs the same path with Dolphin in place of the console. If that works and the console does not, the problem is the hardware, the network or Swiss.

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
| `held BITS`, `stick X Y`, `cstick X Y` | controller, added to the real one |
| `watch ADDRESS`, `shot`, `where`, `quit` | |

There is no password. Anyone on the network who can reach Swiss can start programs on the console, which is how Swiss works; keep it on a network you trust.
