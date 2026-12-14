/* Read-only wrapper-target proof, a probe add-on to CPM #7 164b516 (unchanged).
 *
 * MEX: wrapper_target(matlabroot, provider_path, log_path)
 *
 * For each measured BLAS/LAPACK entry point, start at the global definition in
 * MATLAB's wrapper (dgemm_/ddot_ in <root>/bin/glnxa64/libmwblas.so,
 * dgeqrf_/dpotrf_ in <root>/bin/glnxa64/libmwlapack.so) and follow the
 * machine-code dispatch chain without executing it: endbr64, jmp rel8/rel32,
 * jmp *slot(%rip) (with an optional bnd prefix), and the pairs
 * mov slot(%rip),%rax; jmp *%rax and mov slot(%rip),%r11; jmp *%r11. Every
 * code address must lie in an r-x file mapping whose path, device and inode
 * match the owning object; every slot must lie in a readable mapping of a
 * loaded object (dladdr), and is only read. The chain ends when it reaches an
 * r-x mapping of the qualified provider (verdict provider), another object it
 * cannot decode further (undecoded, with the first 16 bytes), an unbound lazy
 * PLT entry (lazy_unbound), an unmapped address, or 8 hops.
 *
 * No setters, no calls into BLAS/LAPACK, no environment changes, no library
 * loading (RTLD_NOLOAD only). Offsets are relative to each object's load base.
 *
 * Double indirection (v1, 30 Nov 2026): mov GOT(<entry>vector)(%rip),%rax; jmp *(%rax),
 * the instructions of MATLAB's four wrappers in the static record of run 46316546091
 * (README.md says what that record does not show). The GOT slot holds
 * the address of the wrapper's data variable <entry>vector (dgemm_vector, ...), and the
 * jump goes to the function pointer stored in that variable, which is filled at run time
 * (when and by what has not been observed). The GOT slot and then the variable
 * are only read, never written. The variable must lie in a readable, non-executable
 * mapping of a loaded object. Its vector row says own only if it is the <entry>vector that
 * dlsym finds from the wrapper handle and also lies in the wrapper library itself, because
 * dlsym searches the wrapper's dependencies too. Otherwise the row says foreign, which the
 * reader refuses. A NULL slot is null_slot, an
 * unmapped variable unmapped_vector, a NULL pointer null_vector, and a pointer that
 * still lies in the wrapper itself (an unfilled resolver stub) unfilled_vector. A filled
 * pointer is then followed like any other code address.
 */
#define _GNU_SOURCE
#include "mex.h"
#include <dlfcn.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>

#define MAX_HOPS 8
static const char *const ENTRY[4] = { "dgemm_", "ddot_", "dgeqrf_", "dpotrf_" };
static const char *const WRAPPER[4] = { "libmwblas.so", "libmwblas.so", "libmwlapack.so", "libmwlapack.so" };

struct mapping { int found; char perms[5]; unsigned long inode; unsigned int maj, min; char path[PATH_MAX]; };

static struct mapping mapping_of(uintptr_t address) {
    struct mapping m; memset(&m, 0, sizeof m);
    FILE *maps = fopen("/proc/self/maps", "r");
    if (!maps) return m;
    char line[4096 + PATH_MAX];
    while (fgets(line, sizeof line, maps)) {
        unsigned long lo, hi, offset, inode; unsigned int maj, min; char perms[5]; int name = 0;
        if (sscanf(line, "%lx-%lx %4s %lx %x:%x %lu %n", &lo, &hi, perms, &offset, &maj, &min, &inode, &name) != 7) continue;
        if (address >= lo && address < hi) {
            char *mapped = line + name;
            mapped[strcspn(mapped, "\n")] = '\0';
            m.found = 1; memcpy(m.perms, perms, 5); m.inode = inode; m.maj = maj; m.min = min;
            snprintf(m.path, sizeof m.path, "%s", name > 0 ? mapped : "");
            break;
        }
    }
    fclose(maps);
    return m;
}

/* An executable, non-writable file mapping of the object dladdr names. */
static int code_owner(uintptr_t address, char path[PATH_MAX], uintptr_t *base, char perms[5]) {
    Dl_info info; struct stat st;
    if (!dladdr((void *)address, &info) || !info.dli_fname || !realpath(info.dli_fname, path)) return 0;
    struct mapping m = mapping_of(address);
    if (!m.found || stat(path, &st) != 0) return 0;
    if (!(m.perms[0] == 'r' && m.perms[1] == '-' && m.perms[2] == 'x') || strcmp(m.path, path) != 0 ||
        m.inode != (unsigned long)st.st_ino || m.maj != major(st.st_dev) || m.min != minor(st.st_dev)) return 0;
    *base = (uintptr_t)info.dli_fbase; memcpy(perms, m.perms, 5);
    return 1;
}

/* A readable slot inside a loaded object's range (its GOT, data or bss). */
static int slot_owner(uintptr_t slot, char path[PATH_MAX], uintptr_t *base) {
    Dl_info info;
    if (!dladdr((void *)slot, &info) || !info.dli_fname || !realpath(info.dli_fname, path)) return 0;
    struct mapping m = mapping_of(slot), end = mapping_of(slot + sizeof(void *) - 1);
    if (!m.found || !end.found || m.perms[0] != 'r' || end.perms[0] != 'r') return 0;
    *base = (uintptr_t)info.dli_fbase;
    return 1;
}

/* The variable a double-indirect forwarder reads: readable, not executable, 8 bytes wide, in a loaded object. */
static int vector_owner(uintptr_t vec, char path[PATH_MAX], uintptr_t *base) {
    struct mapping m = mapping_of(vec), end = mapping_of(vec + sizeof(void *) - 1);
    if (!m.found || !end.found || m.perms[2] == 'x' || end.perms[2] == 'x') return 0;
    return slot_owner(vec, path, base);
}

static void hex16(const unsigned char *p, char out[33]) {
    for (int i = 0; i < 16; ++i) snprintf(out + 2 * i, 3, "%02x", p[i]);
}

static int32_t rel32(const unsigned char *p) { int32_t v; memcpy(&v, p, 4); return v; }

static void identity(FILE *out, const char *kind, const char *name, const char *path) {
    struct stat st;
    if (stat(path, &st) == 0)
        fprintf(out, "%s\t%s\t%s\t%llu\t%llu\t%llu\n", kind, name, path, (unsigned long long)st.st_dev,
                (unsigned long long)st.st_ino, (unsigned long long)st.st_size);
    else fprintf(out, "%s_unavailable\t%s\t%s\n", kind, name, path);
}

static void follow(FILE *out, const char *symbol, uintptr_t address, const char *provider, const char *wrapper,
                   uintptr_t own_vector) {
    for (int hop = 0; hop <= MAX_HOPS; ++hop) {
        char owner[PATH_MAX], perms[5]; uintptr_t base;
        if (!code_owner(address, owner, &base, perms)) {
            fprintf(out, "target\t%s\tunmapped\t-\t-\t-\n", symbol); return;
        }
        if (strcmp(owner, provider) == 0) {
            Dl_info info; const char *name = dladdr((void *)address, &info) && info.dli_sname && info.dli_saddr == (void *)address
                ? info.dli_sname : "-";
            fprintf(out, "target\t%s\tprovider\t%s\t%lx\t%s\t%s\n", symbol, owner,
                    (unsigned long)(address - base), perms, name);
            return;
        }
        if (hop == MAX_HOPS) { fprintf(out, "target\t%s\thop_limit\t%s\t%lx\n", symbol, owner, (unsigned long)(address - base)); return; }
        const unsigned char *p = (const unsigned char *)address;
        char bytes[33];
        /* The 16 decoded bytes must stay inside the same executable mapping. */
        char end_owner[PATH_MAX], end_perms[5]; uintptr_t end_base;
        if (!code_owner(address + 15, end_owner, &end_base, end_perms) || strcmp(end_owner, owner) != 0) {
            fprintf(out, "target\t%s\tunmapped\t%s\t%lx\n", symbol, owner, (unsigned long)(address - base)); return;
        }
        hex16(p, bytes);
        size_t at = 0;
        if (p[0] == 0xf3 && p[1] == 0x0f && p[2] == 0x1e && p[3] == 0xfa) at = 4;            /* endbr64 */
        const unsigned char *q = p + at;
        uintptr_t next = 0, slot = 0; const char *kind = NULL; int deref = 0;
        if (q[0] == 0xe9) { kind = "jmp_rel32"; next = address + at + 5 + (intptr_t)rel32(q + 1); }
        else if (q[0] == 0xeb) { kind = "jmp_rel8"; next = address + at + 2 + (intptr_t)(int8_t)q[1]; }
        else if (q[0] == 0xff && q[1] == 0x25) { kind = "jmp_slot"; slot = address + at + 6 + (intptr_t)rel32(q + 2); }
        else if (q[0] == 0xf2 && q[1] == 0xff && q[2] == 0x25) { kind = "bnd_jmp_slot"; slot = address + at + 7 + (intptr_t)rel32(q + 3); }
        else if (q[0] == 0x48 && q[1] == 0x8b && q[2] == 0x05 && q[7] == 0xff && q[8] == 0x20) {
            kind = "mov_rax_jmp_deref"; deref = 1; slot = address + at + 7 + (intptr_t)rel32(q + 3);
        } else if (q[0] == 0x48 && q[1] == 0x8b && q[2] == 0x05 && q[7] == 0xff && q[8] == 0xe0) {
            kind = "mov_rax_jmp"; slot = address + at + 7 + (intptr_t)rel32(q + 3);
        } else if (q[0] == 0x4c && q[1] == 0x8b && q[2] == 0x1d && q[7] == 0x41 && q[8] == 0xff && q[9] == 0xe3) {
            kind = "mov_r11_jmp"; slot = address + at + 7 + (intptr_t)rel32(q + 3);
        } else if (q[0] == 0x68 || (q[0] == 0xff && q[1] == 0x35)) {
            /* push imm32 (a lazy .plt entry) or push PLT0: the slot is not bound yet. */
            fprintf(out, "target\t%s\tlazy_unbound\t%s\t%lx\t%s\n", symbol, owner, (unsigned long)(address - base), bytes);
            return;
        } else {
            fprintf(out, "target\t%s\tundecoded\t%s\t%lx\t%s\n", symbol, owner, (unsigned long)(address - base), bytes);
            return;
        }
        fprintf(out, "hop\t%s\t%d\t%s\t%s\t%lx\t%s\n", symbol, hop, kind, owner, (unsigned long)(address - base), bytes);
        if (slot) {
            char slot_path[PATH_MAX]; uintptr_t slot_base;
            if (!slot_owner(slot, slot_path, &slot_base)) { fprintf(out, "target\t%s\tunmapped_slot\t-\t-\n", symbol); return; }
            memcpy(&next, (const void *)slot, sizeof next);                                   /* read only */
            fprintf(out, "slot\t%s\t%d\t%s\t%lx\n", symbol, hop, slot_path, (unsigned long)(slot - slot_base));
            if (deref) {
                uintptr_t vec = next; char vec_path[PATH_MAX]; uintptr_t vec_base;
                if (!vec) { fprintf(out, "target\t%s\tnull_slot\t%s\t%lx\n", symbol, slot_path, (unsigned long)(slot - slot_base)); return; }
                if (!vector_owner(vec, vec_path, &vec_base)) { fprintf(out, "target\t%s\tunmapped_vector\t-\t-\n", symbol); return; }
                fprintf(out, "vector\t%s\t%d\t%s\t%lx\t%s\n", symbol, hop, vec_path, (unsigned long)(vec - vec_base),
                        own_vector && vec == own_vector && strcmp(vec_path, wrapper) == 0 ? "own" : "foreign");
                memcpy(&next, (const void *)vec, sizeof next);                                /* read only */
                if (!next) { fprintf(out, "target\t%s\tnull_vector\t%s\t%lx\n", symbol, vec_path, (unsigned long)(vec - vec_base)); return; }
                char fp_owner[PATH_MAX], fp_perms[5]; uintptr_t fp_base;
                if (code_owner(next, fp_owner, &fp_base, fp_perms) && strcmp(fp_owner, wrapper) == 0) {
                    fprintf(out, "target\t%s\tunfilled_vector\t%s\t%lx\n", symbol, fp_owner, (unsigned long)(next - fp_base));
                    return;
                }
            }
        }
        address = next;
    }
}

void run_wrapper_target(FILE *out, const char *root, const char *provider_in) {
    char provider[PATH_MAX];
    fprintf(out, "wrapper_target\tv1\n");
    if (!realpath(provider_in, provider)) { fprintf(out, "provider_unavailable\t%s\n", provider_in); return; }
    identity(out, "provider", "-", provider);
    void *hp = dlopen(provider, RTLD_LAZY | RTLD_NOLOAD);
    for (int i = 0; i < 4; ++i) {
        char wrapper_in[PATH_MAX], wrapper[PATH_MAX];
        snprintf(wrapper_in, sizeof wrapper_in, "%s/bin/glnxa64/%s", root, WRAPPER[i]);
        if (!realpath(wrapper_in, wrapper)) { fprintf(out, "wrapper_unavailable\t%s\t%s\n", ENTRY[i], wrapper_in); continue; }
        identity(out, "wrapper", ENTRY[i], wrapper);
        void *hw = dlopen(wrapper, RTLD_LAZY | RTLD_NOLOAD);
        if (!hw) { fprintf(out, "wrapper_unloaded\t%s\t%s\n", ENTRY[i], wrapper); continue; }
        void *global = dlsym(RTLD_DEFAULT, ENTRY[i]), *own = dlsym(hw, ENTRY[i]);
        char owner[PATH_MAX], perms[5]; uintptr_t base;
        if (!global || global != own || !code_owner((uintptr_t)global, owner, &base, perms) || strcmp(owner, wrapper) != 0) {
            fprintf(out, "entry_unavailable\t%s\t%s\n", ENTRY[i], wrapper);
        } else {
            fprintf(out, "entry\t%s\t%s\t%lx\t%s\n", ENTRY[i], wrapper, (unsigned long)((uintptr_t)global - base), perms);
            char vector_name[64];
            snprintf(vector_name, sizeof vector_name, "%svector", ENTRY[i]);
            void *own_vector = dlsym(hw, vector_name);
            follow(out, ENTRY[i], (uintptr_t)global, provider, wrapper, (uintptr_t)own_vector);
        }
        dlclose(hw);
        void *expected = hp ? dlsym(hp, ENTRY[i]) : NULL;
        if (expected && code_owner((uintptr_t)expected, owner, &base, perms) && strcmp(owner, provider) == 0)
            fprintf(out, "export\t%s\t%s\t%lx\n", ENTRY[i], provider, (unsigned long)((uintptr_t)expected - base));
        else fprintf(out, "export\t%s\t%s\t-\n", ENTRY[i], provider);
    }
    if (hp) dlclose(hp);
    fprintf(out, "wrapper_target_end\n");
}

void mexFunction(int nlhs, mxArray *plhs[], int nrhs, const mxArray *prhs[]) {
    (void)plhs;
    if (nlhs || nrhs != 3 || !mxIsChar(prhs[0]) || !mxIsChar(prhs[1]) || !mxIsChar(prhs[2]))
        mexErrMsgIdAndTxt("cpm:wrapper_target", "wrapper_target(matlabroot, provider, log)");
    char *root = mxArrayToString(prhs[0]), *provider = mxArrayToString(prhs[1]), *log = mxArrayToString(prhs[2]);
    FILE *out = root && provider && log ? fopen(log, "w") : NULL;
    if (out) { run_wrapper_target(out, root, provider); fclose(out); }
    mxFree(root); mxFree(provider); mxFree(log);
    if (!out) mexErrMsgIdAndTxt("cpm:wrapper_target", "cannot write wrapper-target evidence");
}
