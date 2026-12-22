#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Run the production DMA-BUF sender and receiver against each other over a
simulated link that corrupts, truncates, merges and loses frames, and loses or
delays control messages, while WRs are canceled and their buffers reused. A WR
may fail and stop its rails, but the receiver must never complete it with wrong
data, and corrupt frames alone must not fail it."""
import re
from smoke_support import ROOT, declaration, functions, run_c

dmabuf = (ROOT / "kernel/verbs_dmabuf.c").read_text()
control = (ROOT / "kernel/verbs_control.c").read_text()


def struct(name):
    return declaration(dmabuf, rf"^struct {name} \{{[\s\S]*?^\}};")


types = "\n".join([
    "struct tbv_dmabuf_batch;", struct("tbv_dmabuf_frame"), struct("tbv_dmabuf_lane"),
    struct("tbv_dmabuf_post_group"), struct("tbv_dmabuf_batch"), struct("tbv_dmabuf_job"),
    declaration(dmabuf, r"^enum tbv_dmabuf_rx_state \{[\s\S]*?^\};"),
    struct("tbv_dmabuf_rx"), struct("tbv_dmabuf_tx_ctx"),
])
body = functions(dmabuf, (
    "tbv_dmabuf_rx_active", "tbv_dmabuf_same", "tbv_dmabuf_complete",
    "tbv_dmabuf_frame_init", "tbv_dmabuf_batch_alloc_impl", "tbv_dmabuf_batch_reset",
    "tbv_dmabuf_batch_drain", "tbv_dmabuf_cancel", "tbv_dmabuf_batch_wait", "tbv_dmabuf_rx_notify",
    "tbv_dmabuf_rx_finish", "tbv_dmabuf_batch_corrupt", "tbv_dmabuf_rx_resend", "tbv_dmabuf_rx_reap_impl",
    "tbv_dmabuf_rx_cached", "tbv_dmabuf_rx_prepare", "tbv_dmabuf_control_request",
))
body += "\n" + functions(control, ("tbv_ctrl_xdomain_exchange",))
sender = functions(dmabuf, (
    "tbv_dmabuf_tx_build", "tbv_dmabuf_tx_arm", "tbv_dmabuf_tx_post",
    "tbv_dmabuf_tx_wait_dma", "tbv_dmabuf_tx_wait_done", "tbv_dmabuf_tx_batch",
))
# functions() starts at the name's line; these two return on the line before.
sender = re.sub(r"^(tbv_dmabuf_tx_wait_\w+\()", r"static enum tbv_dmabuf_tx_event \1", sender, flags=re.M)
shim = r"""
#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include "proto/verbs_dmabuf.h"
#include "tools/ci/perf-noop.h"
/* Small batches: every WR below spans several of them. */
#undef TBV_DMABUF_BATCH_FRAMES
#define TBV_DMABUF_BATCH_FRAMES 6u
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#include "proto/dmabuf_tx_fsm.h"
typedef int atomic_t;
typedef long long atomic64_t;
typedef int wait_queue_head_t;
typedef uintptr_t dma_addr_t;
struct work_struct { int unused; };
struct list_head { struct list_head *next, *prev; };
struct tb_ring;
struct ring_frame { dma_addr_t buffer_phy; struct list_head list;
    void (*callback)(struct tb_ring *, struct ring_frame *, bool); u32 size, flags, eof, sof; };
#define TBV_DATA_PDF_FRAME_START 1
#define TBV_DATA_PDF_FRAME_END 3
#define RING_DESC_CRC_ERROR 1
#define RING_DESC_BUFFER_OVERRUN 4
#define TBV_DMABUF_CANCEL_DRAIN_MS 200
#define SZ_2M (2u << 20)
#define ENOTSUPP 524
#define container_of(p, type, member) ((type *)((char *)(p) - offsetof(type, member)))
#define list_for_each_entry(pos, head, member) \
    for (struct list_head *n_ = (head)->next; n_ != (head) && \
         ((pos) = container_of(n_, __typeof__(*(pos)), member), 1); n_ = n_->next)
#define INIT_LIST_HEAD(l) ((l)->next = (l)->prev = (l))
#define DIV_ROUND_UP(a, b) (((a) + (b) - 1) / (b))
#define min_t(t, a, b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
#define clamp_t(t, v, lo, hi) min_t(t, ((t)(v) > (t)(lo) ? (t)(v) : (t)(lo)), hi)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define atomic_read(p) (*(p))
#define atomic_set(p, v) (*(p) = (v))
#define atomic64_inc(p) (++*(p))
#define atomic64_add(v, p) (*(p) += (v))
#define atomic_dec_return(p) (--*(p))
#define atomic_dec_and_test(p) (!--*(p))
#define atomic_cmpxchg(p, o, n) (*(p) == (o) ? (*(p) = (n), (o)) : *(p))
#define smp_rmb() ((void)0)
#define dma_rmb() ((void)0)
#define dma_wmb() ((void)0)
#define mutex_lock(m) (assert(!*(m)), *(m) = 1)
#define mutex_unlock(m) (assert(*(m)), *(m) = 0)
#define init_waitqueue_head(q) (*(q) = 0)
#define wake_up_all(q) ((void)(q))
#define msecs_to_jiffies(ms) (ms)
#define jiffies_to_msecs(j) (j)
#define time_before(a, b) ((long)((a) - (b)) < 0)
#define time_after_eq(a, b) (!time_before(a, b))
#define pr_debug(...) ((void)0)
#define pr_warn_ratelimited(...) ((void)0)
#define mod_delayed_work(wq, w, d) ((void)(d))
/* Rings that were stopped may be gone. */
#define flush_work(w) ((void)(w), assert(!stopped))
#define IS_ERR(p) ((uintptr_t)(p) > (uintptr_t)-4096)
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define DMA_BIDIRECTIONAL 0
#define dma_sync_sgtable_for_device(...) ((void)0)
#define TB_CFG_PKG_XDOMAIN_REQ 6
#define TB_CFG_PKG_XDOMAIN_RESP 7
#define system_highpri_wq NULL
#define wait_event_timeout(q, cond, t) \
    ({ (void)(q); int left_ = (t); while (!(cond) && left_-- > 0) tick(); (cond) ? 1 : 0; })
static unsigned long jiffies;
static bool stopped;
static void tick(void);
struct device { int unused; };
struct tb_ring { bool is_tx; u32 size; int link; struct work_struct work; };
struct tbv_rail;
struct tbv_path { struct tbv_rail *rail; struct tb_ring *tx_ring, *rx_ring;
    u64 data_tx_completed, data_rx_completed, tx_bytes, rx_bytes; int local_transmit_path; };
struct tb_xdomain { u64 route; void *local_uuid; };
struct tbv_control { int refs; };
struct tbv_state { int lock; struct list_head peers; u8 native_host_id[16];
    u64 data_tx_completed, data_rx_completed, data_tx_canceled, data_rx_canceled, data_rx_bad_frame; };
struct tbv_peer { struct list_head node; struct tbv_state *state; struct tb_xdomain *xd;
    bool remote_host_known; u8 remote_host_id[16]; u64 dmabuf_rx_token; int control_lock; };
struct tbv_rail { struct tbv_peer *peer; struct tbv_path path; int refs; u32 rail_id; int dmabuf_quarantine_reason; };
struct tbv_host_dma_map { int sgt; };
struct tbv_mr; struct tbv_dmabuf_mr;
struct tbv_dmabuf_cache;
struct tbv_ctrl_pending { struct tbv_dmabuf_wire key; int done; };
struct tbv_dmabuf_buffer { struct tbv_dmabuf_mr *mr; struct tbv_mr *host_mr; bool uncached;
    u64 offset, wr_id; void *owner, *context;
    int (*copy)(void *, u32, void *, u32, bool); bool (*alive)(void *); int (*finish)(void *, int); };
"""
world = r"""
#define RAILS 2u
#define MAX_BYTES (4096u * 26)
static struct {
    struct tbv_dmabuf_rx rx;
    int rx_lock, tx_lock, rx_watchdog, rx_wait, rx_complete_work;
    void *active_context; struct tbv_dmabuf_batch *active_batch;
} dmabuf_engine;
static atomic64_t dmabuf_resend_tx, dmabuf_resend_rx, dmabuf_cancel_unposted, dmabuf_cancel_drained, dmabuf_cancel_stopped,
    dmabuf_copy_chunks, dmabuf_copy_bytes, dmabuf_host_tx_frames, dmabuf_host_rx_frames;
static const bool dmabuf_coalesce_copy = true, dmabuf_verbs = true;
static unsigned int dmabuf_busy_retry_us, dmabuf_status_retry_us;
static struct device device;
static struct tb_ring tx_rings[RAILS], rx_rings[RAILS];
static struct tb_xdomain xdomain;
static struct tbv_state state;
static struct tbv_peer peer;
static struct tbv_rail rails[RAILS];
static struct tbv_control ctrl;
static u8 source[MAX_BYTES], target[MAX_BYTES], expected[MAX_BYTES];
static u32 wr_bytes;
static bool gpu, wr_alive, rx_worker;
static unsigned finishes;
static int finished;
static struct tbv_ctrl_pending *pending_done;

/* Faults, each one in `rate` (0: never). */
static struct { unsigned corrupt, truncate, split, merge, lose, stall, no_request, no_reply, late, stray, no_done, cancel, unplug; } rate;
static unsigned corrupted, lost, late_used, strays, cancels, unplugs, burst, tails_dropped, shifted[RAILS];
static bool chance(unsigned n) { return n && !(rand() % n); }

/* A link keeps its frames in order, also after the sender's DMA is done with
 * them. The receiver must have armed a descriptor for every frame. */
struct flight { u8 data[4096]; u32 size, sof, eof; bool head, tail; struct ring_frame *tx; struct tb_ring *ring; };
static struct flight *links[RAILS][256];
static struct ring_frame *posted[RAILS][256];
static unsigned nlink[RAILS], nposted[RAILS], sent[RAILS], stalled;

static void tbv_dmabuf_complete(struct tb_ring *ring, struct ring_frame *frame, bool canceled);
static void post(struct tb_ring *ring, struct ring_frame *f) {
    int i = ring->link;
    assert(f->list.next == &f->list && !f->flags && !stopped);
    if (!ring->is_tx) { posted[i][nposted[i]++] = f; assert(nposted[i] < 256); return; }
    struct flight *w = calloc(1, sizeof(*w));
    w->size = f->size ?: 4096; w->sof = f->sof; w->eof = f->eof; w->tx = f; w->ring = ring;
    memcpy(w->data, (void *)f->buffer_phy, w->size);
    links[i][nlink[i]++] = w; assert(nlink[i] < 256);
}
static void deliver(int i) {
    struct flight *w = links[i][0];
    if (!w->tail && chance(rate.split)) {
        /* The first part of a frame that shows up in two; the rest is next. */
        struct flight *head = malloc(sizeof(*head));
        *head = *w; head->head = w->tail = true; head->size = w->size = 256;
        w = head;
    } else {
        memmove(links[i], links[i] + 1, --nlink[i] * sizeof(links[i][0])); sent[i]--;
        if (!w->tail && chance(rate.lose)) { lost++; free(w); return; }
    }
    /* Its end got lost: the next frame runs into it and overruns the buffer. */
    bool merged = !w->head && !w->tail && sent[i] && !links[i][0]->tail && chance(rate.merge);
    if (merged) {
        struct flight *next = links[i][0];
        memmove(links[i], links[i] + 1, --nlink[i] * sizeof(links[i][0])); sent[i]--;
        w->eof = next->eof; w->size = 4096; lost++; free(next);
    }
    if (!nposted[i]) {
        /* The NHI drops it. Only a tail, or a frame whose descriptor a tail
         * took, may get here: the sender never sends what nobody armed. */
        assert(w->tail || shifted[i]);
        if (w->tail) tails_dropped++; else shifted[i]--;
        free(w); return;
    }
    if (w->tail) shifted[i]++;
    struct ring_frame *f = posted[i][0];
    memmove(posted[i], posted[i] + 1, --nposted[i] * sizeof(posted[i][0]));
    f->size = w->size % 4096; f->sof = w->sof; f->eof = w->eof; f->flags = 0;
    if (burst || chance(rate.corrupt) || w->head || w->tail || merged) {
        if (burst) burst--;
        corrupted++; f->flags = RING_DESC_CRC_ERROR | (merged ? RING_DESC_BUFFER_OVERRUN : 0);
        for (u32 k = 0; k < w->size; k++) w->data[k] ^= 0x5a;
    } else if (chance(rate.truncate)) {
        corrupted++; f->flags = RING_DESC_CRC_ERROR;
        w->size = w->size > 256 ? w->size - 256 : 1; f->size = w->size; f->eof = 9;
    }
    memcpy((void *)f->buffer_phy, w->data, w->size);
    free(w);
    tbv_dmabuf_complete(&rx_rings[i], f, false);
}
static int tbv_dmabuf_rx_reap(void);
static void stop_rails(void);
void tbv_dmabuf_cancel(void *context);
/* One jiffy: some frames move, and the receiver's workers may run. */
static void tick(void) {
    jiffies++;
    /* QP flush. The WR completes when cancel returns, and its owner writes
     * something else to the buffer. */
    if (chance(rate.cancel) && wr_alive && !dmabuf_engine.tx_lock &&
        dmabuf_engine.active_batch && dmabuf_engine.active_batch->submitted) {
        wr_alive = false; cancels++;
        tbv_dmabuf_cancel(source);
        for (u32 k = 0; k < MAX_BYTES; k++) source[k] ^= 0xa5;
    }
    for (u32 i = 0; i < RAILS; i++)
        if (nlink[i] && links[i][0]->tail) deliver(i);
    /* The rails go away while a batch waits for its resend. */
    if (chance(rate.unplug) && !stopped && dmabuf_engine.rx.state == TBV_DMABUF_RX_ARMED &&
        !dmabuf_engine.rx.batch.pending && !dmabuf_engine.tx_lock) { unplugs++; stop_rails(); }
    if (stalled) stalled--;
    else if (chance(rate.stall)) stalled = 40;
    for (int n = rand() % 16; n > 0; n--) {
        int i = rand() % RAILS;
        if (sent[i] < nlink[i] && rand() & 1) {
            struct flight *w = links[i][sent[i]++];
            tbv_dmabuf_complete(w->ring, w->tx, false);
            w->tx = NULL;
        } else if (sent[i] && !stalled) {
            deliver(i);
        }
    }
    if (dmabuf_engine.rx_lock) return;
    if (rx_worker || chance(10)) {
        rx_worker = false;
        if (dmabuf_engine.rx.state == TBV_DMABUF_RX_ARMED) {
            mutex_lock(&dmabuf_engine.rx_lock); tbv_dmabuf_rx_reap(); mutex_unlock(&dmabuf_engine.rx_lock);
        }
    }
}
static void queue_rx_worker(void) { rx_worker = true; }
#define queue_work(wq, w) queue_rx_worker()
static void tbv_dmabuf_retry_sleep(unsigned int *us) { (void)us; tick(); }
static void tbv_dmabuf_batch_kick(struct tbv_dmabuf_batch *b, bool tx) { (void)b; (void)tx; }
static bool tbv_control_fault_frame(void) { return false; }
static bool tbv_dmabuf_rail_ready(struct tbv_rail *r) { (void)r; return !stopped; }
static struct device *tb_ring_dma_device(struct tb_ring *r) { (void)r; return &device; }
static bool tbv_dma_device_ready(struct device *d) { return d; }
static struct tbv_host_dma_map *tbv_host_dma_map(struct tbv_mr *m, struct device *d) { (void)m; (void)d; return NULL; }
static int tbv_host_dma_address(struct tbv_mr *m, struct tbv_host_dma_map *h, u64 o, u32 b, dma_addr_t *a) {
    (void)m; (void)h; (void)o; (void)b; (void)a; return -EINVAL;
}
/* GPU memory: the NHI reads and writes the user's pages. */
static int tbv_dmabuf_address(struct tbv_dmabuf_mr *mr, struct device *d, u64 o, u32 b, dma_addr_t *a) {
    (void)d; (void)b; *a = (uintptr_t)mr + o; return 0;
}
static int tbv_dmabuf_lane_alloc(struct tbv_dmabuf_lane *l, const struct tbv_dmabuf_buffer *b, bool tx) {
    (void)tx;
    l->frames = calloc(l->count, sizeof(*l->frames));
    if (!b->mr) { l->staging_bytes = l->count * 4096; l->staging = calloc(l->count, 4096);
        l->staging_dma = (uintptr_t)l->staging; }
    return 0;
}
static int tbv_dmabuf_batch_alloc_impl(struct tbv_dmabuf_batch *, const struct tbv_dmabuf_wire *,
                                       const struct tbv_dmabuf_buffer *, bool);
#define tbv_dmabuf_batch_alloc tbv_dmabuf_batch_alloc_impl
static int tbv_dmabuf_batch_post(struct tbv_dmabuf_batch *b, bool tx) {
    if (stopped) return -ENOTCONN;
    b->submitted = true;
    for (u32 i = 0; i < b->count; i++)
        for (u32 n = 0; n < b->lanes[i].count; n++)
            post(tx ? b->lanes[i].rail->path.tx_ring : b->lanes[i].rail->path.rx_ring,
                 &b->lanes[i].frames[n].frame);
    return 0;
}
static void stop_rails(void) {
    stopped = true;
    for (u32 i = 0; i < RAILS; i++) {
        while (nposted[i]) { struct ring_frame *f = posted[i][--nposted[i]]; tbv_dmabuf_complete(&rx_rings[i], f, true); }
        for (unsigned n = 0; n < nlink[i]; n++) { if (links[i][n]->tx) tbv_dmabuf_complete(links[i][n]->ring, links[i][n]->tx, true); free(links[i][n]); }
        nlink[i] = sent[i] = 0;
    }
}
static void tbv_dmabuf_stop_rail(struct tbv_rail *r) { (void)r; stop_rails(); }
static void tbv_dmabuf_batch_drop(struct tbv_dmabuf_batch *b, bool abort) {
    if (abort && b->submitted) stop_rails();
    /* Metadata may go only when no ring can still complete into it. */
    assert(!b->submitted || !atomic_read(&b->pending));
    for (u32 i = 0; i < b->count; i++) { free(b->lanes[i].frames); free(b->lanes[i].staging); b->lanes[i].rail->refs--; }
    memset(b, 0, sizeof(*b));
}
static void tbv_rail_put(struct tbv_rail *r) { r->refs--; }
static void tbv_control_get(struct tbv_control *c) { c->refs++; }
static void tbv_control_put(struct tbv_control *c) { if (c) c->refs--; }
static void tbv_control_done(struct tbv_control *c, const struct tbv_dmabuf_wire *m, int status) {
    if (c && !chance(rate.no_done) && pending_done && tbv_dmabuf_wire_same(&pending_done->key, m, true))
        pending_done->done = status;
}
static void tbv_dmabuf_credit_next(struct tbv_control *c) { (void)c; }
static void tbv_dmabuf_spec_cancel(void) { assert(0); }
static int tbv_dmabuf_spec_prepare(struct tbv_state *s, struct tbv_dmabuf_wire *m) { (void)s; (void)m; assert(0); return 0; }
static bool tbv_dmabuf_credit_match(const struct tbv_dmabuf_wire *a, const struct tbv_dmabuf_wire *b) { (void)a; (void)b; return false; }
enum { CREDIT_READOPTED };
static void tbv_dmabuf_credit_count(int c) { (void)c; }
static struct tbv_rail *tbv_dmabuf_find_lane(struct tbv_state *s, const struct tbv_dmabuf_wire *m, u32 i) {
    (void)s; assert(m->lanes[i].path < RAILS);
    if (stopped) return NULL;
    rails[m->lanes[i].path].refs++; return &rails[m->lanes[i].path];
}
static int copy(void *context, u32 offset, void *data, u32 bytes, bool to_mr) {
    assert(offset + bytes <= MAX_BYTES);
    if (to_mr) memcpy((u8 *)context + offset, data, bytes); else memcpy(data, (u8 *)context + offset, bytes);
    return 0;
}
static bool alive(void *context) { return context != source || wr_alive; }
static int finish(void *context, int status) {
    assert(context == target); finishes++; finished = status;
    /* The receiver's WR succeeds: these must be the bytes that were sent. */
    if (!status) assert(!memcmp(expected, target, wr_bytes));
    return status;
}
static int tbv_ibdev_dmabuf_begin(struct tbv_state *s, struct tbv_rail *r, const struct tbv_native_data_header *h,
                                  struct tbv_dmabuf_buffer *b) {
    (void)s; (void)r; (void)h;
    *b = (struct tbv_dmabuf_buffer){ .mr = gpu ? (void *)target : NULL, .context = target,
        .copy = copy, .alive = alive, .finish = finish };
    return 0;
}
static int tbv_dmabuf_control_request(struct tbv_peer *, struct tbv_control *, struct tbv_dmabuf_wire *);
/* The core matches a response by route only: one delayed past its request's
 * timeout answers the next request instead. */
static u8 late[TBV_DMABUF_WIRE_SIZE];
static bool have_late;
static int tb_xdomain_request(struct tb_xdomain *xd, const void *req, size_t reqlen, int t1,
                              void *resp, size_t resplen, int t2, unsigned timeout) {
    struct tbv_dmabuf_wire m, old;
    (void)t1; (void)t2; (void)resplen;
    tick();
    if (chance(rate.no_request)) { jiffies += timeout; return -ETIMEDOUT; }
    assert(!tbv_dmabuf_wire_parse(req, reqlen, &m) && !m.status);
    u16 op = m.op;
    tbv_dmabuf_control_request(&peer, &ctrl, &m);
    m.op |= TBV_DMABUF_REPLY;
    assert(tbv_dmabuf_wire_build(resp, resplen, &m, xd->route) > 0);
    if (have_late) {
        have_late = false;
        assert(!tbv_dmabuf_wire_parse(late, sizeof(late), &old));
        if (rate.stray) { memcpy(resp, late, sizeof(late)); strays++; return 0; }
        if (op == TBV_DMABUF_STATUS && old.op == m.op && tbv_dmabuf_wire_same(&old, &m, true)) {
            /* Its own reply is now the one that comes late. */
            u8 own[TBV_DMABUF_WIRE_SIZE];
            memcpy(own, resp, sizeof(own)); memcpy(resp, late, sizeof(late)); memcpy(late, own, sizeof(late));
            have_late = true; late_used++; return 0;
        }
    }
    if (chance(rate.no_reply)) { jiffies += timeout; return -ETIMEDOUT; }
    if (op == TBV_DMABUF_STATUS && chance(rate.late)) {
        memcpy(late, resp, sizeof(late)); have_late = true; jiffies += timeout; return -ETIMEDOUT;
    }
    return 0;
}
"""
sender_world = r"""
static int tbv_dmabuf_exchange(struct tbv_peer *p, struct tbv_ctrl_pending *pending,
                               const struct tbv_dmabuf_wire *m, u32 timeout) {
    (void)pending; return tbv_ctrl_xdomain_exchange(p, m, timeout, NULL);
}
static struct tbv_ctrl_pending *tbv_control_open(struct tbv_peer *p, const struct tbv_dmabuf_wire *m) {
    (void)p; pending_done = calloc(1, sizeof(*pending_done)); pending_done->key = *m; return pending_done;
}
static void tbv_control_close(struct tbv_ctrl_pending *p) { assert(p == pending_done); free(p); pending_done = NULL; }
static struct tbv_control *tbv_control_of(struct tbv_ctrl_pending *p) { (void)p; return &ctrl; }
static u32 tbv_control_reply_credit(struct tbv_ctrl_pending *p) { (void)p; return 0; }
static int tbv_control_notify(struct tbv_control *c, const struct tbv_dmabuf_wire *m) { (void)c; (void)m; assert(0); return 0; }
static void tbv_dmabuf_credit_adopted(const u8 *h, u32 c) { (void)h; (void)c; }
static u32 tbv_dmabuf_credit_settle(struct tbv_state *s, const u8 *h, const struct tbv_dmabuf_wire *m) { (void)s; (void)h; (void)m; return 0; }
static void tbv_dmabuf_tx_wait_rnr(struct tbv_dmabuf_tx_ctx *c) { (void)c; assert(0); }
static int tbv_control_wait_done(struct tbv_ctrl_pending *p, u32 ms) {
    while (!p->done && ms--) tick();
    return p->done ?: TBV_DMABUF_BUSY;
}
static int tbv_dmabuf_tx_paths(struct tbv_dmabuf_job *job, struct tbv_dmabuf_wire *m, struct tbv_dmabuf_batch *b) {
    (void)job;
    for (u32 i = 0; i < RAILS; i++) { rails[i].refs++; b->lanes[b->count++].rail = &rails[i]; m->lanes[i].path = i; }
    m->count = b->count;
    return 0;
}
"""
cases = r"""
static u64 token;
static int send_wr(u32 bytes) {
    struct tbv_dmabuf_job job = { .state = &state, .route = &rails[0], .retries = 7, .timeout = 2000,
        .hdr = { .opcode = TBV_NATIVE_DATA_OP_RDMA_WRITE_IMM, .flags = TBV_NATIVE_DATA_F_RAW_STREAM,
                 .src_qp = 3, .dest_qp = 4, .length = bytes, .psn = token & 0xffffff } };
    struct tbv_dmabuf_tx_ctx c = { .job = &job, .peer = &peer, .fast = rand() & 1 };
    int ret;
    job.buffer = (struct tbv_dmabuf_buffer){ .mr = gpu ? (void *)source : NULL, .context = source,
        .copy = copy, .alive = alive };
    c.m.token = ++token; c.m.hdr = job.hdr;
    do {
        ret = tbv_dmabuf_tx_batch(&c);
        c.offset += c.m.bytes;
    } while (!ret && c.offset < bytes);
    return ret;
}
static void reset_world(void) {
    memset(&dmabuf_engine, 0, sizeof(dmabuf_engine));
    memset(nposted, 0, sizeof(nposted)); memset(nlink, 0, sizeof(nlink)); memset(sent, 0, sizeof(sent)); memset(shifted, 0, sizeof(shifted));
    stopped = rx_worker = have_late = false; ctrl.refs = 1;
    for (u32 i = 0; i < RAILS; i++) assert(!rails[i].refs);
}
static unsigned good, failed;
static void new_wr(u32 bytes) {
    for (u32 i = 0; i < MAX_BYTES; i++) source[i] = expected[i] = rand();
    memset(target, 0xee, sizeof(target));
    wr_bytes = bytes; gpu = rand() & 1; wr_alive = true;
}
/* One WR. Whatever happened, success means exact data and clean rings. */
static int run(bool must_succeed) {
    u32 bytes = 32 * (1 + rand() % (MAX_BYTES / 32));
    unsigned lost_before = lost, corrupted_before = corrupted, finishes_before = finishes;
    int ret;
    new_wr(bytes);
    ret = send_wr(bytes);
    if (!ret) {
        good++;
        assert(!memcmp(source, target, bytes) && lost == lost_before && !stopped);
        assert(finishes == finishes_before + 1 && !finished);
        for (u32 i = 0; i < RAILS; i++) assert(!nlink[i] && !nposted[i] && !rails[i].refs);
        assert(ctrl.refs == 1);
    } else {
        failed++;
        assert(!must_succeed && stopped);
        /* Without a lost or split frame, only a batch that was corrupt every
         * time it was sent may fail, or one held up by another request's reply. */
        assert(lost != lost_before || rate.split || (rate.stray && (ret == -EPROTO || ret == -ETIMEDOUT)) ||
               (ret == -EBADMSG && corrupted - corrupted_before > TBV_DMABUF_MAX_RESENDS));
        /* With DONE lost the receiver may have succeeded, on checked data. */
        assert(finishes == finishes_before + 1 && (finished || rate.stray));
        reset_world();
    }
    return ret;
}
int main(void) {
    peer.node.next = peer.node.prev = &state.peers; state.peers.next = state.peers.prev = &peer.node;
    peer.state = &state; peer.xd = &xdomain; peer.remote_host_known = true;
    for (u32 i = 0; i < RAILS; i++) {
        tx_rings[i] = (struct tb_ring){ .is_tx = true, .size = 256, .link = i };
        rx_rings[i] = (struct tb_ring){ .size = 256, .link = i };
        rails[i] = (struct tbv_rail){ .peer = &peer, .rail_id = i,
            .path = { .tx_ring = &tx_rings[i], .rx_ring = &rx_rings[i] } };
        rails[i].path.rail = &rails[i];
    }
    reset_world();
    srand(1);
    for (int n = 0; n < 300; n++) run(true);
    assert(!dmabuf_resend_tx && !dmabuf_resend_rx);
    /* A bad frame now and then, whole or cut short, with every control loss. */
    for (int n = 0; n < 1500; n++) {
        rate.corrupt = 100; rate.truncate = 200;
        if (n & 1) { rate.no_request = rate.no_reply = 40; rate.no_done = 3; rate.late = 4; rate.stall = 60; }
        else rate.no_request = rate.no_reply = rate.no_done = rate.late = rate.stall = 0;
        run(false);
    }
    unsigned resends = dmabuf_resend_tx;
    assert(resends > 200 && late_used > 20 && dmabuf_resend_rx >= dmabuf_resend_tx);
    assert(failed < 20);
    printf("corrupt frames: %u WRs exact, %u gave up, %u resends, %u late replies ignored\n",
           good, failed, resends, late_used);
    /* Exactly as many bad attempts as a batch may resend still succeed... */
    memset(&rate, 0, sizeof(rate));
    for (int n = 0; n < 200; n++) { burst = 1; run(true); assert(!burst); }
    /* ...a link that corrupts everything stops its rails, */
    failed = 0; rate.corrupt = 1;
    for (int n = 0; n < 50; n++) assert(run(false) == -EBADMSG);
    /* and so does every lost frame, with or without corrupt ones. */
    good = failed = lost = 0; rate.lose = 60;
    for (int n = 0; n < 300; n++) { rate.corrupt = n & 1 ? 40 : 0; run(false); }
    assert(failed && good);
    unsigned lost_only = failed; rate.lose = 0; rate.merge = 60;
    for (int n = 0; n < 300; n++) { rate.corrupt = n & 1 ? 40 : 0; run(false); }
    assert(failed > lost_only); rate.merge = 0;
    printf("lost or merged frames: %u WRs exact without one, %u stopped their rails\n", good, failed);
    /* A frame that shows up in two parts shifts the ones behind it, or its
     * second part finds no descriptor. */
    good = failed = 0; rate.lose = 0; rate.split = 100;
    for (int n = 0; n < 300; n++) { rate.corrupt = n & 1 ? 40 : 0; run(false); }
    assert(failed && good && tails_dropped);
    /* Rails that went away before a resend: no ring is touched any more. */
    failed = 0; rate.split = 0; rate.corrupt = 25; rate.unplug = 10;
    for (int n = 0; n < 300; n++) {
        new_wr(32 * (1 + rand() % (MAX_BYTES / 32)));
        send_wr(wr_bytes);
        if (!stopped) continue;
        failed++;
        if (tbv_dmabuf_rx_active(&dmabuf_engine.rx)) tbv_dmabuf_rx_finish(-ENOTCONN);
        reset_world();
    }
    assert(failed && unplugs > 20);
    rate.unplug = 0;
    /* A late reply may also answer a later batch or WR. */
    good = failed = 0; rate.split = 0; rate.corrupt = 40; rate.stall = 30; rate.late = 4; rate.stray = 1;
    for (int n = 0; n < 300; n++) run(false);
    assert(failed && good && strays > 20);
    /* A WR canceled while its frames are out or wait for DONE. finish() checks
     * what the receiver got. */
    memset(&rate, 0, sizeof(rate)); have_late = false;
    resends = dmabuf_resend_tx; unsigned drained = 0, stops = 0;
    for (int n = 0; n < 1500; n++) {
        rate.cancel = 60; rate.no_done = 2; rate.corrupt = n & 1 ? 25 : 0;
        new_wr(32 * (1 + rand() % (MAX_BYTES / 32)));
        int ret = send_wr(wr_bytes);
        assert(!ret || ret == -EBADMSG || (ret == -ECANCELED && !wr_alive));
        /* Canceling a WR on a clean link never costs the rails. */
        assert(!stopped || rate.corrupt);
        if (stopped) { stops++; reset_world(); }
        else {
            drained += !wr_alive;
            /* Canceled between two batches: the receiver's watchdog ends it. */
            if (tbv_dmabuf_rx_active(&dmabuf_engine.rx)) {
                assert(ret == -ECANCELED && dmabuf_engine.rx.state == TBV_DMABUF_RX_OPEN);
                tbv_dmabuf_rx_finish(-ETIMEDOUT);
            }
            for (u32 i = 0; i < RAILS; i++) assert(!nlink[i] && !nposted[i] && !rails[i].refs);
        }
    }
    assert(cancels > 150 && drained > 100 && stops && dmabuf_resend_tx > resends);
    printf("canceled WRs: %u, %u batches finished, %u WRs stopped their rails\n", cancels, drained, stops);
    puts("Verbs resend: PASS (never wrong data; corrupt frames resent, lost frames fail closed)");
    return 0;
}
"""
reap = "\nstatic int tbv_dmabuf_rx_reap(void) { return tbv_dmabuf_rx_reap_impl(); }\n"
protos = "static bool tbv_dmabuf_rx_active(const struct tbv_dmabuf_rx *rx);\n"
run_c("resend", shim + types + world + protos + body + reap + sender_world + sender + cases)
