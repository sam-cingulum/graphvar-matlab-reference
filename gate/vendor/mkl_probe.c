#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <link.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <stdint.h>
#include <unistd.h>
#ifndef CPM_PREFLIGHT
#include "mex.h"
#endif

/* Inspect loaded objects only. RTLD_NOLOAD is required; no setters, no MKL link.
 *
 * Getters, by the export inventory of MATLAB R2026b's mkl.so (run 46253901459):
 * the public MKL_Get_Max_Threads, MKL_Domain_Get_Max_Threads and MKL_Get_Dynamic
 * are NOT exported; the internal mkl_serv_get_max_threads,
 * mkl_serv_domain_get_max_threads and mkl_serv_get_dynamic are, next to
 * MKL_CBWR_Get and MKL_Get_Version_String. Those internal names are resolved
 * exactly as spelled there; no other spelling is looked up or called. Their C
 * ABI is by value: oneMKL 2026.0's libmkl_intel_thread.so.3 defines
 * int mkl_serv_domain_get_max_threads(int domain) reading the domain from %edi,
 * mkl_serv_get_max_threads() is that function with domain -1, and the public
 * C header declares MKL_CBWR_Get(int). The 2025.3 runtime is not available
 * offline; the build pin in hash_loaded.py limits the claim to the measured one.
 *
 * Intel oneMKL 2026.0 installed C headers, independently SHA256 pinned:
 * mkl_service.h 02ff230034b626727576886decbdce2a01b76728e59b9d708e884d5bd153e2c7
 * mkl_types.h 0039030497854ba329fe20f6a89bef50c9ab3901f44a1aaef39fbc842a1a0cc4
 * Runtime MATLAB version remains separately measured, not assumed identical.
 * mkl_service.h:93 declares int MKL_Domain_Get_Max_Threads(int) and :148 int
 * MKL_CBWR_Get(int). mkl_types.h:119 MKL_DOMAIN_BLAS 1, :123 MKL_DOMAIN_LAPACK
 * 5, :128 MKL_CBWR_BRANCH 1, :129 MKL_CBWR_ALL ~0, :137 MKL_CBWR_BRANCH_OFF 1,
 * :138 MKL_CBWR_AUTO 2, :139 MKL_CBWR_COMPATIBLE 3. There is no separate
 * mkl_cbwr.h in oneMKL 2026.0. Every constant used is printed as a "constant"
 * row with its header line, and the parser requires these exact values. */
enum { QUERY_COUNT = 5, DOMAIN_BLAS = 1, DOMAIN_LAPACK = 5,
       CBWR_BRANCH = 1, CBWR_ALL = ~0, CBWR_BRANCH_OFF = 1, CBWR_AUTO = 2, CBWR_COMPATIBLE = 3,
       BACKEND_COUNT = 4 };
enum { Q_MAX_THREADS = 0, Q_DOMAIN_THREADS = 1, Q_DYNAMIC = 2, Q_VERSION = 3, Q_CBWR = 4 };
struct query { const char *name; void *fn; char provider[PATH_MAX]; int ambiguous; char perms[5]; };
/* Fortran BLAS/LAPACK entry points of the measured kernels: GEMM and dot
 * (BLAS), QR and Cholesky factorisation (LAPACK). Their owning objects are
 * recorded from the qualified provider and from the global scope. */
static const char *const BACKEND[BACKEND_COUNT] = { "dgemm_", "ddot_", "dgeqrf_", "dpotrf_" };
typedef int (*mkl_scalar_query)(void);
typedef int (*mkl_domain_query)(int);
typedef int (*mkl_cbwr_query)(int);
typedef void (*mkl_version_query)(char *, int);
struct probe { FILE *out; const char *root; struct query q[QUERY_COUNT]; int noload; };

static int inside_root(const char *path, const char *root) {
    size_t n = strlen(root);
    return strncmp(path, root, n) == 0 && path[n] == '/';
}

static int eligible(const char *path, const char *root) {
    const char *base = strrchr(path, '/');
    return inside_root(path, root) && base &&
        (strstr(base, "mkl") || strstr(base, "mwblas"));
}

static void identity(FILE *out, const char *path) {
    struct stat st;
    if (stat(path, &st) == 0)
        fprintf(out, "library\t%s\t%llu\t%llu\t%llu\n", path,
            (unsigned long long)st.st_dev, (unsigned long long)st.st_ino,
            (unsigned long long)st.st_size);
}

/* The address must lie in a readable, executable, non-writable mapping whose
 * maps pathname is exactly the provider path and whose device/inode equal it. */
static int mapped_identity(const void *address, const char *path, char perms_out[5]) {
    struct stat st;
    if (!address || stat(path,&st) != 0) return 0;
    FILE *maps=fopen("/proc/self/maps","r");
    if (!maps) return 0;
    char line[4096 + PATH_MAX]; int found=0;
    while (fgets(line,sizeof(line),maps)) {
        unsigned long lo,hi,offset,inode; unsigned int maj,min; char perms[5]; int name=0;
        if (sscanf(line,"%lx-%lx %4s %lx %x:%x %lu %n",&lo,&hi,perms,&offset,&maj,&min,&inode,&name)!=7) continue;
        if ((uintptr_t)address >= lo && (uintptr_t)address < hi) {
            char *mapped=line+name;
            mapped[strcspn(mapped,"\n")]='\0';
            found=name>0 && inode==(unsigned long)st.st_ino && maj==major(st.st_dev) && min==minor(st.st_dev) &&
                perms[0]=='r' && perms[1]=='-' && perms[2]=='x' && strcmp(mapped,path)==0;
            if (found && perms_out) memcpy(perms_out,perms,5);
            break;
        }
    }
    fclose(maps); return found;
}

/* FIPS 180-4 SHA-256 of the provider file bytes, read through one descriptor
 * whose device/inode/size must equal the path's before and after the read. */
struct sha256 { uint32_t h[8]; uint64_t bits; unsigned char block[64]; size_t used; };
static const uint32_t K256[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2 };
#define ROR(x,n) (((x) >> (n)) | ((x) << (32 - (n))))
static void sha_block(struct sha256 *s, const unsigned char *p) {
    uint32_t w[64], a,b,c,d,e,f,g,h;
    for (int i=0;i<16;++i) w[i]=(uint32_t)p[4*i]<<24|(uint32_t)p[4*i+1]<<16|(uint32_t)p[4*i+2]<<8|p[4*i+3];
    for (int i=16;i<64;++i) {
        uint32_t s0=ROR(w[i-15],7)^ROR(w[i-15],18)^(w[i-15]>>3), s1=ROR(w[i-2],17)^ROR(w[i-2],19)^(w[i-2]>>10);
        w[i]=w[i-16]+s0+w[i-7]+s1;
    }
    a=s->h[0];b=s->h[1];c=s->h[2];d=s->h[3];e=s->h[4];f=s->h[5];g=s->h[6];h=s->h[7];
    for (int i=0;i<64;++i) {
        uint32_t t1=h+(ROR(e,6)^ROR(e,11)^ROR(e,25))+((e&f)^(~e&g))+K256[i]+w[i];
        uint32_t t2=(ROR(a,2)^ROR(a,13)^ROR(a,22))+((a&b)^(a&c)^(b&c));
        h=g;g=f;f=e;e=d+t1;d=c;c=b;b=a;a=t1+t2;
    }
    s->h[0]+=a;s->h[1]+=b;s->h[2]+=c;s->h[3]+=d;s->h[4]+=e;s->h[5]+=f;s->h[6]+=g;s->h[7]+=h;
}
static void sha_init(struct sha256 *s) {
    static const uint32_t iv[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    memcpy(s->h,iv,sizeof(iv)); s->bits=0; s->used=0;
}
static void sha_update(struct sha256 *s, const unsigned char *p, size_t n) {
    s->bits+=(uint64_t)n*8;
    while (n) {
        size_t take=64-s->used; if (take>n) take=n;
        memcpy(s->block+s->used,p,take); s->used+=take; p+=take; n-=take;
        if (s->used==64) { sha_block(s,s->block); s->used=0; }
    }
}
static void sha_final(struct sha256 *s, char hex[65]) {
    uint64_t bits=s->bits; unsigned char pad=0x80, zero=0, len[8];
    sha_update(s,&pad,1);
    while (s->used!=56) sha_update(s,&zero,1);
    for (int i=0;i<8;++i) len[i]=(unsigned char)(bits>>(56-8*i));
    sha_update(s,len,8);
    for (int i=0;i<8;++i) snprintf(hex+8*i,9,"%08x",s->h[i]);
}
static int same_file(const struct stat *a, const struct stat *b) {
    return a->st_dev==b->st_dev && a->st_ino==b->st_ino && a->st_size==b->st_size &&
        a->st_mtim.tv_sec==b->st_mtim.tv_sec && a->st_mtim.tv_nsec==b->st_mtim.tv_nsec;
}
/* Returns 1 and prints a digest row, or 0 and prints digest_unavailable. */
static int provider_digest(FILE *out, const char *phase, const char *path) {
    struct stat named, opened, after;
    char hex[65]={0};
    int fd=open(path,O_RDONLY|O_CLOEXEC);
    if (fd<0 || stat(path,&named)!=0 || fstat(fd,&opened)!=0 || !S_ISREG(opened.st_mode) || !same_file(&named,&opened)) {
        if (fd>=0) close(fd);
        fprintf(out,"digest_unavailable\t%s\t%s\n",phase,path); return 0;
    }
    struct sha256 s; sha_init(&s);
    static unsigned char buffer[1<<20];
    ssize_t n; unsigned long long total=0; int failed=0;
    while ((n=read(fd,buffer,sizeof(buffer)))!=0) {
        if (n<0) { failed=1; break; }
        sha_update(&s,buffer,(size_t)n); total+=(unsigned long long)n;
    }
    if (fstat(fd,&after)!=0 || !same_file(&opened,&after) || stat(path,&after)!=0 || !same_file(&opened,&after) ||
        total!=(unsigned long long)opened.st_size) failed=1;
    close(fd);
    if (failed) { fprintf(out,"digest_unavailable\t%s\t%s\n",phase,path); return 0; }
    sha_final(&s,hex);
    fprintf(out,"digest\t%s\t%s\t%s\t%llu\n",phase,path,hex,total);
    return 1;
}

static int loaded(struct dl_phdr_info *info, size_t size, void *data) {
    (void)size;
    struct probe *p = data;
    char path[PATH_MAX];
    if (!info->dlpi_name || !*info->dlpi_name ||
        !realpath(info->dlpi_name, path) || !eligible(path, p->root)) return 0;
    identity(p->out, path);
    void *h = dlopen(info->dlpi_name, RTLD_LAZY | RTLD_NOLOAD);
    if (!h) { p->noload = 1; fprintf(p->out, "noload_unavailable\t%s\n", path); return 0; }
    for (int i = 0; i < QUERY_COUNT; ++i) {
        struct query *q = &p->q[i];
        void *fn = dlsym(h, q->name);
        Dl_info provider;
        char resolved[PATH_MAX];
        if (!fn || !dladdr(fn, &provider) || !provider.dli_fname ||
            !realpath(provider.dli_fname, resolved) || !eligible(resolved, p->root) ||
            !mapped_identity(fn,resolved,NULL)) continue;
        if (q->fn && q->fn != fn) { q->ambiguous = 1; continue; }
        q->fn = fn;
        snprintf(q->provider, sizeof(q->provider), "%s", resolved);
    }
    dlclose(h);
    return 0;
}

static void env_value(FILE *out, const char *key) {
    const char *v = getenv(key);
    const char *safe = !v ? "<unset>" : !*v ? "<empty>" :
        (!strcmp(v,"1") || !strcmp(v,"0") || !strcmp(v,"COMPATIBLE")) ? v : "<unexpected redacted>";
    fprintf(out, "native_getenv\t%s\t%s\n", key, safe);
}

/* Owner of one backend symbol, resolved through a handle or the global scope. */
static void backend_owner(FILE *out, const char *scope, void *handle, const char *symbol) {
    void *fn = dlsym(handle, symbol);
    Dl_info owner; char resolved[PATH_MAX]; char perms[5]={0};
    if (!fn || !dladdr(fn,&owner) || !owner.dli_fname || !realpath(owner.dli_fname,resolved)) {
        fprintf(out,"backend\t%s\t%s\tunresolved\t-\n",scope,symbol); return;
    }
    fprintf(out,"backend\t%s\t%s\t%s\t%s\n",scope,symbol,resolved,
        mapped_identity(fn,resolved,perms) ? perms : "not_executable_mapped");
}

static void backends(FILE *out, const char *provider) {
    void *h = dlopen(provider, RTLD_LAZY | RTLD_NOLOAD);
    for (int i=0; i<BACKEND_COUNT; ++i) {
        if (h) backend_owner(out,"provider",h,BACKEND[i]);
        else fprintf(out,"backend\tprovider\t%s\tunresolved\t-\n",BACKEND[i]);
        backend_owner(out,"global",RTLD_DEFAULT,BACKEND[i]);
    }
    if (h) dlclose(h);
}

/* MKL_CBWR_Get read raw, as a record only: whenever exactly one eligible, mapped,
 * executable provider defines it, even if the rest of the provider set fails. The
 * validator never lets these rows qualify a phase. A library that could not be
 * searched (noload) may hide a second definition, so nothing is read then. */
static void cbwr_records(FILE *out, const struct probe *p) {
    const struct query *q = &p->q[Q_CBWR];
    if (p->noload || !q->fn || q->ambiguous || !mapped_identity(q->fn,q->provider,NULL)) return;
    fprintf(out,"unqualified_record\t%s:BRANCH\t%d\t%s\n",q->name,
        ((mkl_cbwr_query)q->fn)(CBWR_BRANCH),q->provider);
    fprintf(out,"unqualified_record\t%s:ALL\t%d\t%s\n",q->name,
        ((mkl_cbwr_query)q->fn)(CBWR_ALL),q->provider);
}

static void run_probe(FILE *out, const char *root) {
    struct probe p = { .out=out, .root=root,
        .q={{.name="mkl_serv_get_max_threads"}, {.name="mkl_serv_domain_get_max_threads"},
            {.name="mkl_serv_get_dynamic"}, {.name="MKL_Get_Version_String"},
            {.name="MKL_CBWR_Get"}} };
    fprintf(out,"header\tmkl_service.h\t02ff230034b626727576886decbdce2a01b76728e59b9d708e884d5bd153e2c7\n");
    fprintf(out,"header\tmkl_types.h\t0039030497854ba329fe20f6a89bef50c9ab3901f44a1aaef39fbc842a1a0cc4\n");
    fprintf(out,"constant\tMKL_DOMAIN_BLAS\t%d\tmkl_types.h:119\n",DOMAIN_BLAS);
    fprintf(out,"constant\tMKL_DOMAIN_LAPACK\t%d\tmkl_types.h:123\n",DOMAIN_LAPACK);
    fprintf(out,"constant\tMKL_CBWR_BRANCH\t%d\tmkl_types.h:128\n",CBWR_BRANCH);
    fprintf(out,"constant\tMKL_CBWR_ALL\t%d\tmkl_types.h:129\n",CBWR_ALL);
    fprintf(out,"constant\tMKL_CBWR_BRANCH_OFF\t%d\tmkl_types.h:137\n",CBWR_BRANCH_OFF);
    fprintf(out,"constant\tMKL_CBWR_AUTO\t%d\tmkl_types.h:138\n",CBWR_AUTO);
    fprintf(out,"constant\tMKL_CBWR_COMPATIBLE\t%d\tmkl_types.h:139\n",CBWR_COMPATIBLE);
    env_value(out,"MKL_NUM_THREADS"); env_value(out,"OMP_NUM_THREADS");
    env_value(out,"MKL_CBWR"); env_value(out,"MKL_VERBOSE");
    dl_iterate_phdr(loaded, &p);
    /* A library that could not be re-opened without loading was never searched:
     * the provider set is incomplete, so no getter may be called (noload). */
    int qualified = !p.noload;
    for (int i=0; i<QUERY_COUNT; ++i) {
        struct query *q=&p.q[i];
        if (!q->fn || q->ambiguous || !mapped_identity(q->fn,q->provider,q->perms) ||
            (i && strcmp(q->provider,p.q[0].provider))) qualified = 0;
    }
    fprintf(out,"provider_precheck\t%s\n",qualified?"same_mapped_provider":"unqualified");
    if (!qualified) {
        cbwr_records(out,&p);
        for (int i=0; i<QUERY_COUNT; ++i) {
            struct query *q=&p.q[i];
            fprintf(out,"query_unavailable\t%s\t%s\n",q->name,
                p.noload?"noload_unavailable":q->ambiguous?"ambiguous":!q->fn?"missing":"provider_set_unqualified");
        }
        return;
    }
    struct stat before, after;
    if (stat(p.q[0].provider,&before) != 0) return;
    for (int i=0; i<QUERY_COUNT; ++i)
        fprintf(out,"symbol\tprecheck\t%s\t%s\t%s\n",p.q[i].name,p.q[i].provider,p.q[i].perms);
    /* No getter is called unless the provider's bytes were hashed in process. */
    if (!provider_digest(out,"precheck",p.q[0].provider)) { cbwr_records(out,&p); return; }
    identity(out,p.q[0].provider);
    for (int i=0; i<QUERY_COUNT; ++i) {
        struct query *q=&p.q[i];
        identity(out,q->provider);
        /* Exact case-sensitive C API names are required, and only the spellings that
         * the inventory lists for the provider. All of them are getters. */
        if (i == Q_VERSION) {
            char version[512] = {0};
            ((mkl_version_query)q->fn)(version, (int)sizeof(version));
            version[sizeof(version)-1] = '\0';
            for (char *c=version; *c; ++c) {
                if (*c < 32 || *c > 126) *c = ' ';
            }
            fprintf(out,"query\t%s\t%s\t%s\n",q->name,version,q->provider);
        } else if (i == Q_CBWR) {
            /* Effective CBWR read back from the same loaded provider; getter only. */
            fprintf(out,"query\t%s:BRANCH\t%d\t%s\n",q->name,
                ((mkl_cbwr_query)q->fn)(CBWR_BRANCH),q->provider);
            fprintf(out,"query\t%s:ALL\t%d\t%s\n",q->name,
                ((mkl_cbwr_query)q->fn)(CBWR_ALL),q->provider);
        } else if (i == Q_DOMAIN_THREADS) {
            fprintf(out,"query\t%s:BLAS\t%d\t%s\n",q->name,
                ((mkl_domain_query)q->fn)(DOMAIN_BLAS),q->provider);
            fprintf(out,"query\t%s:LAPACK\t%d\t%s\n",q->name,
                ((mkl_domain_query)q->fn)(DOMAIN_LAPACK),q->provider);
        } else {
            fprintf(out,"query\t%s\t%d\t%s\n",q->name,
                ((mkl_scalar_query)q->fn)(),q->provider);
        }
    }
    identity(out,p.q[0].provider);
    qualified = stat(p.q[0].provider,&after)==0 && before.st_dev==after.st_dev &&
        before.st_ino==after.st_ino && before.st_size==after.st_size;
    for (int i=0; i<QUERY_COUNT; ++i) {
        char perms[5]={0};
        if (!mapped_identity(p.q[i].fn,p.q[i].provider,perms)) qualified=0;
        else fprintf(out,"symbol\tpostcheck\t%s\t%s\t%s\n",p.q[i].name,p.q[i].provider,perms);
    }
    if (!provider_digest(out,"postcheck",p.q[0].provider)) qualified=0;
    fprintf(out,"provider_postcheck\t%s\n",qualified?"same_mapped_provider":"unqualified");
    backends(out,p.q[0].provider);
    env_value(out,"MKL_NUM_THREADS");
}

#ifndef CPM_PREFLIGHT
void mexFunction(int nlhs, mxArray *plhs[], int nrhs, const mxArray *prhs[]) {
    (void)plhs;
    if (nlhs || nrhs != 2 || !mxIsChar(prhs[0]) || !mxIsChar(prhs[1]))
        mexErrMsgIdAndTxt("CPM:ProbeArgs","Expected MATLAB root and log path.");
    char *root=mxArrayToString(prhs[0]);
    char *log=mxArrayToString(prhs[1]);
    char resolved[PATH_MAX];
    if (!root || !log || !realpath(root,resolved)) mexErrMsgIdAndTxt("CPM:ProbePath","Invalid path.");
    FILE *out=fopen(log,"a");
    if (!out) mexErrMsgIdAndTxt("CPM:ProbeLog","Cannot open diagnostic log.");
    run_probe(out,resolved);
    fclose(out); mxFree(root); mxFree(log);
}
#else
/* No-MATLAB ABI preflight (compiled with -DCPM_PREFLIGHT): the same run_probe code, in a standalone
 * process that dlopens MATLAB's own mkl.so (argv[2], inside the MATLAB root argv[1]) and writes the
 * two phase files argv[3] (before) and argv[4] (after), in the format of the MEX probe. The process
 * environment is exactly what the caller set; nothing is set or changed here. A load failure is
 * exit 3, a crash is the signal; the caller refuses the job either way before MATLAB starts. */
int main(int argc, char **argv) {
    char root[PATH_MAX], provider[PATH_MAX];
    if (argc != 5 || !realpath(argv[1], root) || !realpath(argv[2], provider)) {
        fprintf(stderr, "usage: mkl_preflight MATLAB_ROOT PROVIDER BEFORE_LOG AFTER_LOG\n"); return 2;
    }
    void *handle = dlopen(provider, RTLD_LAZY | RTLD_LOCAL); /* lazy binding, as a plain dlopen by an application */
    if (!handle) { fprintf(stderr, "dlopen_failed\t%s\t%s\n", provider, dlerror()); return 3; }
    printf("dlopen_ok\t%s\n", provider);
    for (int phase = 0; phase < 2; ++phase) {
        FILE *out = fopen(argv[3 + phase], "w");
        if (!out) { fprintf(stderr, "cannot open %s\n", argv[3 + phase]); return 4; }
        run_probe(out, root);
        if (fclose(out) != 0) return 4;
    }
    return 0;
}
#endif
