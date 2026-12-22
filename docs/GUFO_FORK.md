# gufo-org fork

neuhaus/donnerkeule at `0d38536`, plus the parts of LostVector/donnerkeule that
apply to Gufo's DMA-BUF descriptor verbs (`make test` runner, descriptor-session
checker, dual Strix Halo doctor, host-integrity tool), plus the changes below for
Gufo's TP=2 pair. LostVector's native framed-path changes are left out: Gufo does
not run `dmabuf_verbs=0`.

## Runtime tuning without a module reload

Writable in `/sys/module/thunderbolt_ibverbs/parameters/`, no `TBV_DEV_PARAMS`
build needed:

| Parameter | Default | Effect |
| --- | --- | --- |
| `dmabuf_poll_us` | 0 | Descriptor ring progress timer, 10..10000 us; 0 keeps IRQ + 10 ms watchdog. A new value applies from the next tick. |
| `dmabuf_status_retry_us` | 100 | Sleep (`v`..`2v` us) before re-polling STATUS while DONE is pending (`status_retry_sleep`). |
| `dmabuf_busy_retry_us` | 1000 | Sleep (`v`..`2v` us) before retrying PREPARE after BUSY, or RNR without a credit (`prepare_retry_sleep`). |

```sh
echo 25 | sudo tee /sys/module/thunderbolt_ibverbs/parameters/dmabuf_poll_us
```

Set the same values on both hosts. The `tbv_perf` tracepoint
(`TBV_PROFILING=1`, the default build) shows which wait each exchange spent its
time in.

## Cable identity in node_desc

Each ib_device's `node_desc` names its cable, not its probe order:

```
$ cat /sys/class/infiniband/usb4_rdma5/node_desc
tbv l=<local host router UUID, 8 bytes> r=<remote, 8 bytes> lane=<n>
```

The `l=` of a device on one host is the `r=` of the device on the same cable on
the other host, whatever names the two hosts gave them (`usb4_rdma0` against
`usb4_rdma5`). Pair devices on that, not on the name.

## Corrupt frames are resent

A batch whose frames all arrived but some with a CRC error is sent again, up to 3
times, instead of stopping its rails until both modules are reloaded. The receiver logs
`rail 0x… received corrupt frames, asking for resend 1 of 3`; `dmabuf_resend_rx` and
`dmabuf_resend_tx` in the debugfs `summary` count them. Lost frames still stop the
rails. To try it on a healthy link, make the receiver treat its 1000th next frame as
corrupt:

```sh
echo 'frame corrupt skip=1000' | sudo tee /sys/module/thunderbolt_ibverbs/parameters/dmabuf_fault
```

Load the same build on both hosts. Details: `docs/GPU_VERBS.md`, "Placement, ordering
and errors".

## Thunderbolt core patch 0004

`tools/thunderbolt-ringfix/patches/0004-...` unregisters the XDomains a removed
domain left unplugged (LostVector's Linux 7.3 XDomain lifetime fix): without it,
unloading `thunderbolt` with peers connected leaves stale XDomains.
