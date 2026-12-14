"""Synthetic loader tests for wrapper_target.c + wrapper_target.py. Mock objects only.

Builds wrapper_target.c with a stub mex.h and a test main, plus mock MATLAB
wrappers (libmwblas.so, libmwlapack.so) and a mock provider (mkl.so) under a
fake MATLAB root, in several dispatch shapes. Each case runs the real C
add-on twice (before and after phases), writes the probe-shaped provider
records the reader cross-checks, and asserts the reader's verdict. Needs cc.
This never shows genuine MATLAB or genuine oneMKL behaviour.
"""
import hashlib
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
CC = ["cc", "-Wall", "-Wextra", "-Werror"]

PROVIDER = """int dgemm_(void){return 11;} int ddot_(void){return 12;}
int dgeqrf_(void){return 13;} int dpotrf_(void){return 14;}
int mkl_impl_dgemm(void){return 21;} int mkl_impl_ddot(void){return 22;}
int mkl_impl_dgeqrf(void){return 23;} int mkl_impl_dpotrf(void){return 24;}
"""
IMPL_ONLY = PROVIDER.split("\n", 2)[2]  # provider exporting only its internal mkl_impl_* names
OTHER = PROVIDER.replace("return 1", "return 3").replace("return 2", "return 4")


def table_wrapper(names, library, symbols=None):
    symbols = symbols or names
    loads = "".join(f't[{i}]=(fn)dlsym(h,"{s}");' for i, s in enumerate(symbols))
    funcs = "".join(f"int {n}(void){{return t[{i}]();}}\n" for i, n in enumerate(names))
    return ("#include <dlfcn.h>\n#include <stdlib.h>\ntypedef int (*fn)(void);\n"
            f"static fn t[{len(names)}];\n"
            "__attribute__((constructor)) static void init(void){"
            f'void *h=dlopen("{library}",RTLD_NOW|RTLD_LOCAL); if(!h) abort(); {loads}}}\n' + funcs)


def plt_wrapper(names):
    decl = "".join(f"int mkl_impl_{n[:-1]}(void);\n" for n in names)
    return decl + "".join(f"int {n}(void){{return mkl_impl_{n[:-1]}();}}\n" for n in names)


def complex_wrapper(names, library):
    # -O0 body with a frame and a call: not a recognised forwarder.
    return table_wrapper(names, library).replace("{return t[", "{int r=0; r+=t[").replace("]();}", "](); return r;}")


def asm_wrapper(names, library, bnd=False):
    """Hand-written forwarders: mov slot(%rip),%rax/%r11 + jmp, or endbr64 + bnd jmp *slot(%rip)."""
    loads = "".join(f't[{i}]=(fn)dlsym(h,"{n}");' for i, n in enumerate(names))
    if bnd:
        bodies = ["endbr64\\n .byte 0xf2\\n jmp *t(%rip)", "endbr64\\n .byte 0xf2\\n jmp *t+8(%rip)"]
    else:
        bodies = ["mov t(%rip),%rax\\n jmp *%rax", "mov t+8(%rip),%r11\\n jmp *%r11"]
    asm = "".join(f".globl {n}\\n.type {n},@function\\n{n}:\\n {b}\\n" for n, b in zip(names, bodies))
    return ("#include <dlfcn.h>\n#include <stdlib.h>\ntypedef int (*fn)(void);\n"
            "__attribute__((visibility(\"hidden\"))) fn t[2];\n"
            "__attribute__((constructor)) static void init(void){"
            f'void *h=dlopen("{library}",RTLD_NOW|RTLD_LOCAL); if(!h) abort(); {loads}}}\n'
            f'__asm__("{asm}");\n')


def deref_wrapper(names, fill, library=None, symbols=None, endbr=False, slot=None):
    """MATLAB's real shape (run 46316546091): mov GOT(<name>vector)(%rip),%rax; jmp *(%rax).

    Each entry has a global data variable <name>vector. fill: provider (the constructor stores dlsym of
    library), null (never filled), stub (a function inside this wrapper, as an unfilled resolver would be).
    slot: instead of the GOT, a private variable holding this raw address (a NULL or unmapped slot)."""
    symbols = symbols or names
    decl = "".join(f"fn {n}vector;\n" for n in names)
    if fill == "function":
        # the "variable" is code: the GOT slot then points into an executable mapping, which is not a data vector
        decl = "".join(f"int {n}vector(void){{return 7;}}\n" for n in names)
    if fill == "provider":
        body = (f'void *h=dlopen("{library}",RTLD_NOW|RTLD_LOCAL); if(!h) abort();'
                + "".join(f'{n}vector=(fn)dlsym(h,"{s}");' for n, s in zip(names, symbols)))
    elif fill == "stub":
        body = "".join(f"{n}vector=stub;" for n in names)
    else:
        body = ""
    asm = ""
    for i, n in enumerate(names):
        load = f"mov {n}vector@GOTPCREL(%rip),%rax" if slot is None else f"mov rawslot{i}(%rip),%rax"
        asm += f".globl {n}\\n.type {n},@function\\n{n}:\\n {'endbr64\\n ' if endbr else ''}{load}\\n jmp *(%rax)\\n"
    raw = "" if slot is None else "".join(
        f'__attribute__((visibility("hidden"))) void *rawslot{i}=(void*){slot};\n' for i in range(len(names)))
    return ("#include <dlfcn.h>\n#include <stdlib.h>\ntypedef int (*fn)(void);\n"
            + decl + raw + "__attribute__((unused)) static int stub(void){return 1;}\n"
            "__attribute__((constructor)) static void init(void){" + body + "}\n"
            f'__asm__("{asm}");\n')


def interposer(names, library):
    """A library loaded RTLD_GLOBAL before the wrappers that defines the same <name>vector variables."""
    decl = "".join(f"fn {n}vector;\n" for n in names)
    fill = "".join(f'{n}vector=(fn)dlsym(h,"{n}");' for n in names)
    return ("#include <dlfcn.h>\n#include <stdlib.h>\ntypedef int (*fn)(void);\n" + decl
            + f'__attribute__((constructor)) static void init(void){{void *h=dlopen("{library}",RTLD_NOW|RTLD_LOCAL); '
            f"if(!h) abort(); {fill}}}\n")


# A provider with more to point at: two unnamed functions, writable data and read-only data.
PROVIDER_MORE = PROVIDER + """typedef int (*fn)(void);
static int hidden_a(void){return 101;} static int hidden_b(void){return 102;}
fn pick(int i){return i?hidden_b:hidden_a;}
int provider_data[4]={1,2,3,4}; const int provider_rodata[4]={5,6,7,8};
"""


def real_wrapper(names, fill="", extra="", vectors=True, load=None, data="", text="", entry_before=""):
    """MATLAB's recorded shape exactly: <name>vector is a global, size-0, untyped symbol in .data (as objdump -T shows
    it), each entry is mov GOT(<name>vector)(%rip),%rax; jmp *(%rax), and a constructor runs `fill`.

    vectors=False: the wrapper uses <name>vector but does not define it. load: what to load into rax instead
    of the GOT slot. data, text: more assembly. entry_before: assembly placed right before the first entry."""
    asm = data
    if vectors:
        asm += ".data\\n.balign 8\\n" + "".join(f".globl {n}vector\\n{n}vector:\\n .quad 0\\n" for n in names)
    asm += ".text\\n"
    for i, n in enumerate(names):
        asm += (f"{entry_before if i == 0 else ''}.globl {n}\\n.type {n},@function\\n{n}:\\n"
                f" mov {load or n + 'vector@GOTPCREL(%rip)'},%rax\\n jmp *(%rax)\\n"
                + (text if i == 0 else "") + " .skip 16,0x90\\n")
    decl = "".join(f"extern fn {n}vector;\n" for n in names)
    return ("#define _GNU_SOURCE\n#include <dlfcn.h>\n#include <stdlib.h>\n#include <sys/mman.h>\n"
            "typedef int (*fn)(void);\ntypedef fn (*pickfn)(int);\n" + decl + extra
            + "__attribute__((constructor)) static void init(void){" + fill + "}\n" + f'__asm__("{asm}");\n')


def open_provider(provider):
    return f'void *h=dlopen("{provider}",RTLD_NOW|RTLD_LOCAL); if(!h) abort(); '


def fill_each(provider, names, expression="(fn)dlsym(h,\"{n}\")"):
    """Store expression ({n} is the entry's name) in every vector of names."""
    return open_provider(provider) + "".join(f"{n}vector={expression.replace('{n}', n)};" for n in names)


BLAS, LAPACK = ["dgemm_", "ddot_"], ["dgeqrf_", "dpotrf_"]

MAIN = r'''#define _GNU_SOURCE
#include <sys/stat.h>
static int test_stat(const char *path, struct stat *st);
#define stat(path, st) test_stat(path, st)
#include "wrapper_target.c"
#undef stat
#include <unistd.h>
/* CPM_TEST_STAT=<ino|maj|min>:<path>: stat reports another inode or device for that file, as if the file now on
   disk were not the one that is mapped. */
static int test_stat(const char *path, struct stat *st){
  int r=stat(path,st); const char *e=getenv("CPM_TEST_STAT");
  if(r==0 && e && strcmp(e+4,path)==0){
    if(!strncmp(e,"ino",3)) st->st_ino+=1;
    else if(!strncmp(e,"maj",3)) st->st_dev=makedev(major(st->st_dev)+1,minor(st->st_dev));
    else st->st_dev=makedev(major(st->st_dev),minor(st->st_dev)+1);}
  return r;}
int mxIsChar(const mxArray *a){return a!=0;}
char *mxArrayToString(const mxArray *a){return strdup(a);}
void mxFree(void *p){free(p);}
void mexErrMsgIdAndTxt(const char *a,const char *b){(void)a;(void)b;abort();}
typedef int (*fn)(void);
int main(int argc,char **argv){
  /* argv: root provider call(0/1) lib... (wrappers loaded RTLD_LAZY|RTLD_GLOBAL, like startup-linked MATLAB libraries) */
  for(int i=4;i<argc;i++) if(!dlopen(argv[i],RTLD_LAZY|RTLD_GLOBAL)) {fprintf(stderr,"%s\n",dlerror());return 3;}
  /* CPM_TEST_MOVE=<path>: the loaded file is renamed, and a hard link to the same inode takes its old path. */
  const char *move=getenv("CPM_TEST_MOVE");
  if(move){char to[PATH_MAX]; snprintf(to,sizeof to,"%s.moved",move); unlink(to);
    if(rename(move,to)||link(to,move)) return 4;}
  if(atoi(argv[3])){const char *n[4]={"dgemm_","ddot_","dgeqrf_","dpotrf_"};
    for(int i=0;i<4;i++){fn f=(fn)dlsym(RTLD_DEFAULT,n[i]); if(f) f();}}
  run_wrapper_target(stdout,argv[1],argv[2]); return 0;}
'''


class Build:
    def __init__(self, base, source_dir=HERE, cflags=()):
        self.base = base
        (base / "wrapper_target.c").write_bytes((source_dir / "wrapper_target.c").read_bytes())
        (base / "mex.h").write_text("typedef char mxArray;\nint mxIsChar(const mxArray *);\n"
                                    "char *mxArrayToString(const mxArray *);\nvoid mxFree(void *);\n"
                                    "void mexErrMsgIdAndTxt(const char *, const char *);\n")
        (base / "main.c").write_text(MAIN)
        subprocess.run([*CC, *cflags, "-I" + str(base), str(base / "main.c"), "-ldl", "-o", str(base / "probe")],
                       check=True)

    def lib(self, path, code, opt="-O2", link=()):
        src = path.with_suffix(".c")
        path.parent.mkdir(parents=True, exist_ok=True)
        src.write_text(code)
        subprocess.run([*CC, opt, "-shared", "-fPIC", str(src), "-ldl", *link, "-o", str(path)], check=True)
        return path


def probe_records(provider):
    st = provider.stat()
    data = provider.read_bytes()
    return "\n".join([f"library\t{provider}\t{st.st_dev}\t{st.st_ino}\t{st.st_size}",
                      f"digest\tprecheck\t{provider}\t{hashlib.sha256(data).hexdigest()}\t{len(data)}",
                      f"query\tMKL_Get_Max_Threads\t1\t{provider}"]) + "\n"


class WrapperTargetTests(unittest.TestCase):
    optimize = False

    DEREF = {"deref": ("provider", {}), "deref_endbr": ("provider", {"endbr": True}), "deref_null": ("null", {}),
             "deref_stub": ("stub", {}), "deref_exec_vector": ("function", {}), "deref_null_slot": ("null", {"slot": 0}),
             "deref_bad_slot": ("null", {"slot": 16}), "deref_decoy": ("decoy", {}),
             "deref_outside": ("outside", {}), "deref_interposed": ("provider", {})}

    def scenario(self, shape, call_after=True, call_before=False, source_dir=HERE, cflags=()):
        with tempfile.TemporaryDirectory(prefix="wrapper-target-") as tmp:
            base = pathlib.Path(tmp).resolve()
            build = Build(base, source_dir, cflags)
            root = base / "matlab"
            g = root / "bin" / "glnxa64"
            provider = build.lib(g / "mkl.so", PROVIDER, "-O0")
            other = build.lib(g / "libother_blas.so", OTHER, "-O0")
            blas_names, lapack_names = ["dgemm_", "ddot_"], ["dgeqrf_", "dpotrf_"]
            preload = []
            if shape in ("table", "table_ibt"):
                ibt = ("-fcf-protection=full",) if shape == "table_ibt" else ()
                blas = build.lib(g / "libmwblas.so", table_wrapper(blas_names, provider), "-O2", link=ibt)
                lapack = build.lib(g / "libmwlapack.so", table_wrapper(lapack_names, provider), "-O2", link=ibt)
            elif shape == "asm_mov":
                blas = build.lib(g / "libmwblas.so", asm_wrapper(blas_names, provider))
                lapack = build.lib(g / "libmwlapack.so", asm_wrapper(lapack_names, provider, bnd=True))
            elif shape == "table_unused":
                blas = build.lib(g / "libmwblas.so", table_wrapper(blas_names, provider))
                lapack = build.lib(g / "libmwlapack.so", table_wrapper(lapack_names, provider))
            elif shape in ("plt_now", "plt_lazy"):
                # A provider linked as a dependency joins the global scope, so here it exports only
                # its internal names; otherwise the global dgeqrf_ would be the provider, not the wrapper.
                provider = build.lib(g / "mkl.so", IMPL_ONLY, "-O0")
                link = [str(provider), "-Wl,-rpath," + str(g), "-Wl,-z," + ("lazy" if shape == "plt_lazy" else "now")]
                blas = build.lib(g / "libmwblas.so", plt_wrapper(blas_names), link=link)
                lapack = build.lib(g / "libmwlapack.so", plt_wrapper(lapack_names), link=link)
            elif shape in self.DEREF:
                fill, extra = self.DEREF[shape]
                target, symbols = provider, None
                if fill == "decoy":
                    fill, target = "provider", other
                if fill == "outside":
                    fill, target, symbols = "provider", build.lib(base / "outside" / "libmwglue.so", table_wrapper(
                        ["glue_dgemm", "glue_ddot", "glue_dgeqrf", "glue_dpotrf"], provider,
                        ["dgemm_", "ddot_", "dgeqrf_", "dpotrf_"]), "-O2"), ["glue_dgemm", "glue_ddot"]
                if shape == "deref_interposed":
                    preload.append(str(build.lib(g / "libmwinterpose.so", interposer(blas_names + lapack_names, provider))))
                blas = build.lib(g / "libmwblas.so", deref_wrapper(blas_names, fill, target, symbols, **extra))
                lapack_symbols = None if symbols is None else ["glue_dgeqrf", "glue_dpotrf"]
                lapack = build.lib(g / "libmwlapack.so", deref_wrapper(lapack_names, fill, target, lapack_symbols, **extra))
            elif shape == "decoy":
                blas = build.lib(g / "libmwblas.so", table_wrapper(blas_names, other))
                lapack = build.lib(g / "libmwlapack.so", table_wrapper(lapack_names, provider))
            elif shape in ("chain", "chain_outside"):
                glue_dir = g if shape == "chain" else base / "outside"
                glue = build.lib(glue_dir / "libmwglue.so", table_wrapper(["glue_dgemm", "glue_ddot"], provider,
                                                                          ["dgemm_", "ddot_"]))
                blas = build.lib(g / "libmwblas.so", table_wrapper(blas_names, glue, ["glue_dgemm", "glue_ddot"]))
                lapack = build.lib(g / "libmwlapack.so", table_wrapper(lapack_names, provider))
            elif shape == "complex":
                blas = build.lib(g / "libmwblas.so", complex_wrapper(blas_names, provider), "-O0")
                lapack = build.lib(g / "libmwlapack.so", table_wrapper(lapack_names, provider))
            elif shape in ("missing_lapack", "unloaded_lapack"):
                blas = build.lib(g / "libmwblas.so", table_wrapper(blas_names, provider))
                lapack = None
                if shape == "unloaded_lapack":
                    build.lib(g / "libmwlapack.so", table_wrapper(lapack_names, provider))
            else:
                raise AssertionError(shape)
            out = base / "out"
            out.mkdir()
            libs = preload + [str(blas)] + ([str(lapack)] if lapack else [])
            for phase, call in (("before", call_before), ("after", call_after)):
                r = subprocess.run([str(base / "probe"), str(root), str(provider), "1" if call else "0", *libs],
                                   capture_output=True, text=True, check=True)
                (out / f"wrapper_{phase}.tsv").write_text(r.stdout)
                (out / f"mkl_{phase}.tsv").write_text(probe_records(provider))
            flags = ["-I", "-O"] if self.optimize else ["-I"]
            r = subprocess.run([sys.executable, *flags, str(source_dir / "wrapper_target.py"), str(out), str(root)],
                               capture_output=True, text=True)
            return r.returncode, (out / "wrapper_target.txt").read_text() if (out / "wrapper_target.txt").exists() else "", \
                (out / "wrapper_after.tsv").read_text()

    def proven(self, shape, **kw):
        code, verdict, raw = self.scenario(shape, **kw)
        self.assertEqual(code, 0, verdict + raw)
        self.assertTrue(verdict.startswith("WRAPPER_TARGETS_PROVIDER | "), verdict + raw)
        return verdict, raw

    def unproven(self, shape, reason, **kw):
        code, verdict, raw = self.scenario(shape, **kw)
        self.assertEqual(code, 0, verdict + raw)
        self.assertTrue(verdict.startswith("WRAPPER_TARGET_UNPROVEN: "), verdict + raw)
        self.assertIn(reason, verdict, raw)

    def test_pointer_table_wrapper_reaches_provider_export(self):
        verdict, raw = self.proven("table")
        self.assertIn("dgemm_=dgemm_ (export", verdict)
        self.assertIn("\tprovider\t", raw)

    def test_bound_plt_wrapper_reaches_provider_internal_symbol(self):
        verdict, _ = self.proven("plt_now")
        self.assertIn("dgemm_=mkl_impl_dgemm (internal", verdict)

    def test_lazy_plt_unbound_before_first_call_fails_closed(self):
        self.unproven("plt_lazy", "ends lazy_unbound", call_before=False)
        self.proven("plt_lazy", call_before=True)

    def test_decoy_library_fails(self):
        self.unproven("decoy", "dgemm_ ends undecoded in")

    def test_chain_through_matlab_object(self):
        verdict, _ = self.proven("chain")
        self.assertIn("2 hops", verdict)

    def test_chain_outside_matlab_root_fails(self):
        self.unproven("chain_outside", "hop outside MATLAB root")

    def test_undecodable_wrapper_fails(self):
        self.unproven("complex", "dgemm_ ends undecoded")

    def test_missing_wrapper_fails(self):
        self.unproven("missing_lapack", "wrapper_unavailable dgeqrf_")
        self.unproven("unloaded_lapack", "wrapper_unloaded dgeqrf_")

    def test_double_indirection_through_the_wrapper_vector_reaches_provider(self):
        # mov GOT(dgemm_vector)(%rip),%rax; jmp *(%rax), the pattern of run 46316546091.
        verdict, raw = self.proven("deref")
        self.assertIn("\tmov_rax_jmp_deref\t", raw)
        self.assertIn("\t48 8b 05".replace(" ", ""), raw)
        self.assertEqual(raw.count("\nvector\t"), 4)
        self.assertEqual(raw.count("\town\n"), 4)
        self.assertRegex(verdict, r"dgemm_=dgemm_ \(export, offset [0-9a-f]+, 1 hops\)")

    def test_double_indirection_with_endbr64(self):
        verdict, raw = self.proven("deref_endbr")
        self.assertIn("\tf30f1efa488b05", raw)

    def test_double_indirection_is_unproven_until_the_vector_is_filled(self):
        # Before any BLAS call a lazily filled vector holds nothing useful: NULL, or a stub inside the wrapper.
        self.unproven("deref_null", "dgemm_ ends null_vector in", call_after=False)
        self.unproven("deref_null", "(the vector variable is NULL (not filled))", call_after=False)
        self.unproven("deref_stub", "dgemm_ ends unfilled_vector in", call_after=False)
        self.unproven("deref_stub", "still points into the wrapper itself", call_after=False)

    def test_double_indirection_null_or_unmapped_slot(self):
        self.unproven("deref_null_slot", "dgemm_ ends null_slot in", call_after=False)
        self.unproven("deref_bad_slot", "dgemm_ ends unmapped_vector in", call_after=False)
        # a "vector" that lies in an executable mapping is code, not the wrapper's data variable
        self.unproven("deref_exec_vector", "dgemm_ ends unmapped_vector in", call_after=False)

    def test_double_indirection_decoy_and_outside_root(self):
        self.unproven("deref_decoy", "dgemm_ ends undecoded in")
        self.unproven("deref_outside", "hop outside MATLAB root")

    def test_double_indirection_through_a_foreign_vector_variable_fails(self):
        # An earlier global library defines dgemm_vector too: the GOT binds there, so the pointer read is not the
        # wrapper's own, even though it is filled with the provider's function.
        self.unproven("deref_interposed", "vector is not the wrapper's own", call_after=False)

    def test_endbr64_forwarder(self):
        verdict, raw = self.proven("table_ibt")
        self.assertIn("\tf30f1efa", raw)

    def test_mov_register_jump_forwarders(self):
        verdict, raw = self.proven("asm_mov")
        self.assertIn("\tmov_rax_jmp\t", raw)
        self.assertIn("\tmov_r11_jmp\t", raw)
        self.assertIn("\tbnd_jmp_slot\t", raw)
        self.assertIn("\tf30f1efaf2ff25", raw)

    # --- compiled cases in MATLAB's recorded shape -------------------------------------------------------------

    def compiled(self, make, env=None):
        """make(build, g, provider) -> the libraries to load, in order. env(g, phase) -> extra environment.

        Returns the reader's verdict and both raw phase records; the mock run and the reader must both succeed."""
        with tempfile.TemporaryDirectory(prefix="wrapper-target-real-") as tmp:
            base = pathlib.Path(tmp).resolve()
            build = Build(base)
            root = base / "matlab"
            g = root / "bin" / "glnxa64"
            provider = build.lib(g / "mkl.so", PROVIDER_MORE, "-O0")
            libs = [str(lib) for lib in make(build, g, provider)]
            out = base / "out"
            out.mkdir()
            raw = {}
            for phase in ("before", "after"):
                r = subprocess.run([str(base / "probe"), str(root), str(provider), "0", *libs], capture_output=True,
                                   text=True, env=dict(os.environ, **(env(g, phase) if env else {})))
                self.assertEqual(r.returncode, 0, f"{phase}: the mock run failed ({r.returncode}) {r.stderr}")
                raw[phase] = r.stdout
                (out / f"wrapper_{phase}.tsv").write_text(r.stdout)
                (out / f"mkl_{phase}.tsv").write_text(probe_records(provider))
            flags = ["-I", "-O"] if self.optimize else ["-I"]
            r = subprocess.run([sys.executable, *flags, str(HERE / "wrapper_target.py"), str(out), str(root)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return (out / "wrapper_target.txt").read_text(), raw

    def real(self, blas=None, lapack=None):
        """The four wrappers in MATLAB's shape, filled with the provider's exports; blas/lapack: keyword overrides."""
        def make(build, g, provider):
            libs = []
            for lib, names, override in (("libmwblas.so", BLAS, blas), ("libmwlapack.so", LAPACK, lapack)):
                options = override(provider, names) if override else {}
                libs.append(build.lib(g / lib, real_wrapper(names, **({"fill": fill_each(provider, names)} | options)), "-O0"))
            return libs
        return make

    def assert_unproven(self, verdict, reason, raw=""):
        self.assertTrue(verdict.startswith("WRAPPER_TARGET_UNPROVEN: "), f"{verdict}{raw}")
        self.assertIn(reason, verdict, raw)

    def test_the_recorded_shape_is_proven(self):
        verdict, raw = self.compiled(self.real())
        self.assertTrue(verdict.startswith("WRAPPER_TARGETS_PROVIDER | "), verdict)
        self.assertEqual(raw["before"], raw["after"])
        self.assertEqual(raw["after"].count("\town\n"), 4)

    def test_a_different_provider_function_in_the_after_phase_is_refused(self):
        # Review finding B1: both targets are unnamed functions of the provider, so only the offset shows the change.
        pick = lambda p, names: {"fill": fill_each(p, names, '((pickfn)dlsym(h,"pick"))(getenv("CPM_TEST_PICK")?1:0)')}
        make = self.real(pick, pick)
        verdict, raw = self.compiled(make)
        self.assertTrue(verdict.startswith("WRAPPER_TARGETS_PROVIDER | "), verdict)
        self.assertIn("dgemm_=- (internal, offset ", verdict)
        verdict, raw = self.compiled(make, env=lambda g, phase: {"CPM_TEST_PICK": "1"} if phase == "after" else {})
        targets = [[r for r in raw[p].split("\n") if r.startswith("target\tdgemm_\tprovider\t")] for p in ("before", "after")]
        self.assertEqual([len(t) for t in targets], [1, 1])
        self.assertTrue(all(t[0].endswith("\tr-xp\t-") for t in targets), targets)
        self.assertNotEqual(targets[0], targets[1])
        self.assertEqual(verdict, "WRAPPER_TARGET_UNPROVEN: dispatch chain changed across phases: "
                         "dgemm_ (target); ddot_ (target); dgeqrf_ (target); dpotrf_ (target)\n")

    def test_a_vector_defined_only_in_a_dependency_is_not_the_wrappers_own(self):
        # Review finding B2: dlsym of the wrapper handle also searches the wrapper's dependencies.
        def make(build, g, provider):
            dep = build.lib(g / "libmwdep.so", "typedef int (*fn)(void);\n" + "".join(f"fn {n}vector;\n" for n in BLAS + LAPACK))
            link = ["-Wl,--no-as-needed", str(dep), "-Wl,-rpath," + str(g)]
            return [build.lib(g / lib, real_wrapper(names, fill_each(provider, names), vectors=False), "-O0", link)
                    for lib, names in (("libmwblas.so", BLAS), ("libmwlapack.so", LAPACK))]
        verdict, raw = self.compiled(make)
        rows = [r.split("\t") for r in raw["after"].split("\n") if r.startswith("vector\t")]
        self.assertEqual(len(rows), 4, raw["after"])
        self.assertTrue(all(r[3].endswith("/libmwdep.so") for r in rows), rows)
        self.assertEqual([r[5] for r in rows], ["foreign"] * 4)
        self.assert_unproven(verdict, "dgemm_ vector is not the wrapper's own dgemm_vector", raw["after"])

    def test_a_wrapper_bound_to_its_own_vector_is_proven_beside_an_interposer(self):
        # An earlier global library defines the same names, but -Bsymbolic binds the wrapper to its own vectors. They
        # are found from the wrapper handle; a global lookup would find the other library's. (--no-relax keeps the
        # linker from turning the GOT load into an lea.)
        def make(build, g, provider):
            first = build.lib(g / "libmwinterpose.so", interposer(BLAS + LAPACK, provider))
            return [first] + [build.lib(g / lib, real_wrapper(names, fill_each(provider, names)), "-O0",
                                        ["-Wl,-Bsymbolic", "-Wl,--no-relax"])
                              for lib, names in (("libmwblas.so", BLAS), ("libmwlapack.so", LAPACK))]
        verdict, raw = self.compiled(make)
        self.assertEqual(raw["after"].count("\town\n"), 4, raw["after"])
        self.assertTrue(verdict.startswith("WRAPPER_TARGETS_PROVIDER | "), verdict)

    def test_an_entry_point_defined_only_in_a_dependency_is_not_the_wrappers(self):
        def make(build, g, provider):
            dep = build.lib(g / "libmwdep.so", real_wrapper(BLAS, fill_each(provider, BLAS)), "-O0")
            return [build.lib(g / "libmwblas.so", "int cpm_empty_wrapper;\n",
                              link=["-Wl,--no-as-needed", str(dep), "-Wl,-rpath," + str(g)]),
                    build.lib(g / "libmwlapack.so", real_wrapper(LAPACK, fill_each(provider, LAPACK)), "-O0")]
        verdict, raw = self.compiled(make)
        self.assertIn("\nentry_unavailable\tdgemm_\t", raw["after"])
        self.assertIn("\nentry_unavailable\tddot_\t", raw["after"])
        self.assert_unproven(verdict, "entry_unavailable dgemm_")

    def test_an_entry_point_interposed_by_an_earlier_library_is_not_the_wrappers(self):
        # The earlier library's dgemm_ is the global definition, though it also reaches the provider.
        def make(build, g, provider):
            return [build.lib(g / "libmwinterpose.so", real_wrapper(BLAS, fill_each(provider, BLAS)), "-O0"),
                    build.lib(g / "libmwblas.so", real_wrapper(BLAS, fill_each(provider, BLAS)), "-O0"),
                    build.lib(g / "libmwlapack.so", real_wrapper(LAPACK, fill_each(provider, LAPACK)), "-O0")]
        verdict, raw = self.compiled(make)
        self.assertIn("\nentry_unavailable\tdgemm_\t", raw["after"])
        self.assertIn("\nentry\tdgeqrf_\t", raw["after"])
        self.assert_unproven(verdict, "entry_unavailable dgemm_")

    def test_another_function_of_the_provider_is_proven_and_recorded(self):
        # Lead decision on review finding S2 (Sam's ruling): the wrapper must reach the qualified provider. There is no
        # same-named-export rule, so the symbol, offset and export/internal flag are recorded for a reader to see.
        verdict, raw = self.compiled(self.real(lambda p, names: {"fill": fill_each(p, names, '(fn)dlsym(h,"ddot_")')}))
        self.assertTrue(verdict.startswith("WRAPPER_TARGETS_PROVIDER | "), verdict)
        target = next(r for r in raw["after"].split("\n") if r.startswith("target\tdgemm_\t")).split("\t")
        self.assertEqual(target[6], "ddot_")
        self.assertIn(f"dgemm_=ddot_ (internal, offset {target[4]}, 1 hops)", verdict)
        self.assertIn(f"ddot_=ddot_ (export, offset {target[4]}, 1 hops)", verdict)

    def test_a_pointer_that_is_not_provider_code_is_unmapped(self):
        # Every code address must lie in a mapping that is exactly r-x. Provider data has the provider's path, device
        # and inode, so only the permissions tell it from code; the reason shows that the decoder itself refuses it.
        page = ('void *p=dlsym(h,"pick"); mprotect((void*)((unsigned long)p & ~4095UL),4096,{}); '.format)
        protect = lambda prot: (lambda p, names: {"fill": open_provider(p) + page(prot)
                                                  + "".join(f"{n}vector=(fn)p;" for n in names)})
        cases = {
            "writable provider data": lambda p, names: {"fill": fill_each(p, names, '(fn)dlsym(h,"provider_data")')},
            "read-only provider data": lambda p, names: {"fill": fill_each(p, names, '(fn)dlsym(h,"provider_rodata")')},
            "provider code made writable": protect("PROT_READ|PROT_WRITE|PROT_EXEC"),
            "provider code made unreadable": protect("PROT_EXEC"),
            "anonymous executable memory": lambda p, names: {
                "fill": "void *m=mmap(0,4096,PROT_READ|PROT_WRITE|PROT_EXEC,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);"
                        + "".join(f"{n}vector=(fn)m;" for n in names)},
            "a wild address": lambda p, names: {"fill": "".join(f"{n}vector=(fn)0x1234;" for n in names)},
        }
        for label, options in cases.items():
            with self.subTest(label=label):
                verdict, raw = self.compiled(self.real(options))
                self.assertIn("\ntarget\tdgemm_\tunmapped\t-\t-\t-\n", raw["after"])
                self.assert_unproven(verdict, "dgemm_ ends unmapped in -")

    def test_the_mapped_file_must_be_the_file_on_disk(self):
        # inode, device major and device minor: the file now at the wrapper's path is not the mapped one.
        for field in ("ino", "maj", "min"):
            with self.subTest(field=field):
                verdict, raw = self.compiled(self.real(), env=lambda g, phase, f=field: {
                    "CPM_TEST_STAT": f"{f}:{g / 'libmwblas.so'}"})
                self.assertIn("\nentry_unavailable\tdgemm_\t", raw["after"])
                self.assert_unproven(verdict, "entry_unavailable dgemm_")

    def test_the_mapped_path_must_be_the_objects_path(self):
        # The loaded wrapper was renamed and a hard link took its path: same inode and device, another mapped path.
        verdict, raw = self.compiled(self.real(), env=lambda g, phase: {"CPM_TEST_MOVE": str(g / "libmwblas.so")})
        self.assertIn("\nentry_unavailable\tdgemm_\t", raw["after"])
        self.assertIn("\nentry\tdgeqrf_\t", raw["after"])
        self.assert_unproven(verdict, "entry_unavailable dgemm_")

    # Two pages in .data of the wrapper, with 8 bytes that start 4 bytes before the second one.
    PAGES = (".data\\n.balign 4096\\n.hidden pages\\n.globl pages\\npages: .skip 4092\\nacross: .quad 0\\n"
             " .balign 4096\\nrawslot: .quad {}\\n")
    EXTRA = 'extern char pages[] __attribute__((visibility("hidden")));\n'

    def test_a_slot_that_is_not_fully_readable_is_never_read(self):
        # Reading any of these bytes would crash the process, so a missing check shows up as a failed mock run.
        for label, first in (("first page", 0), ("second page", 1)):
            with self.subTest(label=label):
                verdict, raw = self.compiled(self.real(lambda p, names, f=first: {
                    "load": "across(%rip)", "data": self.PAGES.format("0"), "extra": self.EXTRA,
                    "fill": fill_each(p, names) + f"mprotect(pages+{4096 * f},4096,PROT_NONE);"}))
                self.assertIn("\ntarget\tdgemm_\tunmapped_slot\t", raw["after"])
                self.assert_unproven(verdict, "dgemm_ ends unmapped_slot in")

    def test_a_vector_that_is_not_fully_readable_is_never_read(self):
        # rawslot sits after the two pages, so it stays readable; it holds the address of the 8 bytes.
        for label, first in (("first page", 0), ("second page", 1)):
            with self.subTest(label=label):
                verdict, raw = self.compiled(self.real(lambda p, names, f=first: {
                    "load": "rawslot(%rip)", "data": self.PAGES.format("across"), "extra": self.EXTRA,
                    "fill": fill_each(p, names) + f"mprotect(pages+{4096 * f},4096,PROT_NONE);"}))
                self.assertIn("\nslot\tdgemm_\t0\t", raw["after"])
                self.assertIn("\ntarget\tdgemm_\tunmapped_vector\t", raw["after"])
                self.assert_unproven(verdict, "dgemm_ ends unmapped_vector in")

    def test_the_decoded_bytes_must_stay_in_executable_code(self):
        # dgemm_'s nine bytes end exactly at a page end, and the next page is readable but not executable.
        verdict, raw = self.compiled(self.real(lambda p, names: {
            "entry_before": ".balign 4096\\n.skip 4087,0x90\\n",
            "text": ".hidden pad\\n.globl pad\\npad: .skip 4096,0x90\\n",
            "extra": 'extern char pad[] __attribute__((visibility("hidden")));\n',
            "fill": fill_each(p, names) + "if((unsigned long)pad & 4095) abort(); mprotect(pad,4096,PROT_READ);"}))
        self.assertIn("\nentry\tdgemm_\t", raw["after"])
        self.assertNotIn("\nhop\tdgemm_\t", raw["after"])
        self.assert_unproven(verdict, "dgemm_ ends unmapped in")

    # --- the reader alone, on written records (no compiler) ----------------------------------------------------

    def read(self, before=None, after=None, mkl=None, mkl_after=None):
        """Run the reader on two good phases. Each edit maps the list of rows to the rows to write.

        Every entry has two hops: its wrapper's double indirection, then a jump through libmwglue.so's slot."""
        with tempfile.TemporaryDirectory(prefix="wrapper-target-read-") as tmp:
            base = pathlib.Path(tmp).resolve()
            root = base / "matlab"
            g = root / "bin" / "glnxa64"
            provider, glue, identity = f"{g}/mkl.so", f"{g}/libmwglue.so", "7\t8\t9"
            rows = ["wrapper_target\tv1", f"provider\t-\t{provider}\t{identity}"]
            for i, (name, lib) in enumerate(zip(BLAS + LAPACK, ["libmwblas.so"] * 2 + ["libmwlapack.so"] * 2)):
                wrapper = f"{g}/{lib}"
                rows += [f"wrapper\t{name}\t{wrapper}\t1\t{2 + i // 2}\t3", f"entry\t{name}\t{wrapper}\te339\tr-xp",
                         f"hop\t{name}\t0\tmov_rax_jmp_deref\t{wrapper}\te339\t" + "488b05201e0000ff20".ljust(32, "0"),
                         f"slot\t{name}\t0\t{wrapper}\t20160", f"vector\t{name}\t0\t{wrapper}\t21648\town",
                         f"hop\t{name}\t1\tjmp_slot\t{glue}\t500\t" + "ff2500010000".ljust(32, "0"),
                         f"slot\t{name}\t1\t{glue}\t600",
                         f"target\t{name}\tprovider\t{provider}\t1141\tr-xp\t-", f"export\t{name}\t{provider}\t999"]
            rows.append("wrapper_target_end")
            probe = [f"library\t{provider}\t{identity}", f"digest\tprecheck\t{provider}\t{'a' * 64}\t9",
                     f"query\tMKL_Get_Max_Threads\t1\t{provider}"]
            out = base / "out"
            out.mkdir()
            for phase, edit, probe_edit in (("before", before, mkl), ("after", after, mkl_after or mkl)):
                (out / f"wrapper_{phase}.tsv").write_text("\n".join(edit(list(rows)) if edit else rows) + "\n")
                (out / f"mkl_{phase}.tsv").write_text("\n".join(probe_edit(list(probe)) if probe_edit else probe) + "\n")
            flags = ["-I", "-O"] if self.optimize else ["-I"]
            r = subprocess.run([sys.executable, *flags, str(HERE / "wrapper_target.py"), str(out), str(root)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return (out / "wrapper_target.txt").read_text()

    @staticmethod
    def swap(*changes):
        """An edit: in the one row that starts with prefix, replace old (which it must hold) with new."""
        def edit(rows):
            for prefix, old, new in changes:
                hits = [i for i, row in enumerate(rows) if row.startswith(prefix)]
                assert len(hits) == 1 and rows[hits[0]].count(old) == 1, (prefix, old, hits)
                rows[hits[0]] = rows[hits[0]].replace(old, new)
            return rows
        return edit

    def test_written_records_are_proven_when_the_phases_agree(self):
        verdict = self.read()
        self.assertTrue(verdict.startswith("WRAPPER_TARGETS_PROVIDER | "), verdict)
        self.assertIn(f"7:8 size=9 sha256={'a' * 64} | dgemm_=- (internal, offset 1141, 2 hops); ", verdict)

    def test_every_field_of_the_chain_must_be_equal_across_phases(self):
        # Review finding B1. Each edit leaves both phases well formed and changes the named fields of one entry.
        hop1, slot1, target = "hop\t{n}\t1", "slot\t{n}\t1", "target\t{n}\t"
        cases = {
            "entry permissions": ([("entry\t{n}\t", "r-xp", "r-xs")], "entry"),
            "entry and hop 0 offset": ([("entry\t{n}\t", "e339", "e440"), ("hop\t{n}\t0", "e339", "e440")], "entry, hops"),
            "hop kind": ([(hop1, "\tjmp_slot\t", "\tbnd_jmp_slot\t")], "hops"),
            "hop library": ([(hop1, "libmwglue.so", "libmwglue2.so")], "hops"),
            "hop offset": ([(hop1, "\t500\t", "\t508\t")], "hops"),
            "hop bytes": ([(hop1, "ff2500010000", "ff2500020000")], "hops"),
            "slot library": ([(slot1, "libmwglue.so", "libmwglue2.so")], "slots"),
            "slot offset": ([("slot\t{n}\t0", "\t20160", "\t20168")], "slots"),
            "vector offset": ([("vector\t{n}\t", "\t21648\t", "\t21650\t")], "vectors"),
            "target offset": ([(target, "\t1141\t", "\t114c\t")], "target"),
            "target permissions": ([(target, "\tr-xp\t", "\tr-xs\t")], "target"),
            "target symbol": ([(target, "\tr-xp\t-", "\tr-xp\tmkl_impl")], "target"),
            "export offset": ([("export\t{n}\t", "\t999", "\t99a")], "export"),
        }
        for label, (changes, fields) in cases.items():
            for name in BLAS + LAPACK:
                for phase in ("before", "after"):
                    with self.subTest(label=label, name=name, phase=phase):
                        edit = self.swap(*[(prefix.replace("{n}", name), old, new) for prefix, old, new in changes])
                        self.assertEqual(self.read(**{phase: edit}), "WRAPPER_TARGET_UNPROVEN: dispatch chain changed "
                                         f"across phases: {name} ({fields})\n")
                        if phase == "after":    # the same change in both phases is no change (the control)
                            self.assertTrue(self.read(before=edit, after=edit).startswith("WRAPPER_TARGETS_PROVIDER | "))

    def test_hop_0_must_be_the_entry_point_in_each_phase(self):
        cases = {"entry offset": [("entry\tdgemm_\t", "e339", "aaaa")], "hop offset": [("hop\tdgemm_\t0", "e339", "aaaa")],
                 "hop library": [("hop\tdgemm_\t0", "libmwblas.so", "libmwlapack.so")]}
        for label, changes in cases.items():
            edit = self.swap(*changes)
            for phases in (("before",), ("after",), ("before", "after")):
                with self.subTest(label=label, phases=phases):
                    verdict = self.read(**{phase: edit for phase in phases})
                    self.assertEqual(verdict, "WRAPPER_TARGET_UNPROVEN: " + "; ".join(
                        f"wrapper_{phase}.tsv: dgemm_ hop 0 is not its entry point" for phase in phases) + "\n")

    def test_a_vector_must_be_in_its_own_wrapper(self):
        # Review finding B2, in the reader: "own" in another library under the root, the same in both phases.
        for other in ("libmwdep.so", "libmwlapack.so"):
            with self.subTest(other=other):
                edit = self.swap(("vector\tdgemm_\t", "libmwblas.so", other))
                self.assert_unproven(self.read(before=edit, after=edit),
                                     "wrapper_before.tsv: dgemm_ vector is not in its wrapper: ")

    def test_the_reader_checks_the_c_code_cannot_fail(self):
        def hops(count):
            def edit(rows):
                rows = [r for r in rows if not r.startswith(("slot\tddot_", "vector\tddot_", "hop\tddot_"))]
                at = next(i for i, r in enumerate(rows) if r.startswith("entry\tddot_"))
                lib = rows[at].split("\t")[2]
                return rows[:at + 1] + [f"hop\tddot_\t{i}\tjmp_rel32\t{lib}\te339\t{'e9'.ljust(32, '0')}"
                                        for i in range(count)] + rows[at + 1:]
            return edit
        self.assertTrue(self.read(hops(8), hops(8)).startswith("WRAPPER_TARGETS_PROVIDER | "))
        self.assert_unproven(self.read(hops(9), hops(9)), "ddot_ too many hops")
        self.assert_unproven(self.read(hops(0), hops(0)), "ddot_ reached the provider without a decoded hop")
        for label, old, new in (("permissions", "\tr-xp\t", "\trw-p\t"), ("offset", "\t1141\t", "\t0x1141\t"),
                                ("path", "mkl.so", "mkl2.so")):
            with self.subTest(label=label):
                edit = self.swap(("target\tddot_\t", old, new))
                self.assert_unproven(self.read(edit, edit), "ddot_ provider target record")

    def test_the_probe_must_name_one_provider_in_both_phases(self):
        digest = self.swap(("digest\t", "a" * 64, "b" * 64))
        self.assert_unproven(self.read(mkl_after=digest), "qualified provider differs across phases")
        for label, extra in (("digest", lambda rows: rows[1].replace("a" * 64, "b" * 64)),
                             ("identity", lambda rows: rows[0].replace("\t7\t8\t9", "\t7\t8\t10"))):
            with self.subTest(label=label):
                self.assert_unproven(self.read(mkl=lambda rows, e=extra: rows + [e(rows)]),
                                     "provider identity or digest not unique")

    def tamper(self, phase, old, new, reason, verdict_prefix="WRAPPER_TARGET_UNPROVEN: ", exit_code=0, deref=False):
        with tempfile.TemporaryDirectory(prefix="wrapper-target-tamper-") as tmp:
            base = pathlib.Path(tmp).resolve()
            build = Build(base)
            root = base / "matlab"; g = root / "bin" / "glnxa64"
            provider = build.lib(g / "mkl.so", PROVIDER, "-O0")
            if deref:
                blas = build.lib(g / "libmwblas.so", deref_wrapper(["dgemm_", "ddot_"], "provider", provider))
                lapack = build.lib(g / "libmwlapack.so", deref_wrapper(["dgeqrf_", "dpotrf_"], "provider", provider))
            else:
                blas = build.lib(g / "libmwblas.so", table_wrapper(["dgemm_", "ddot_"], provider))
                lapack = build.lib(g / "libmwlapack.so", table_wrapper(["dgeqrf_", "dpotrf_"], provider))
            out = base / "out"; out.mkdir()
            for ph in ("before", "after"):
                r = subprocess.run([str(base / "probe"), str(root), str(provider), "0", str(blas), str(lapack)],
                                   capture_output=True, text=True, check=True)
                text = r.stdout
                if ph == phase:
                    text = old(text, provider, root) if callable(old) else text.replace(old, new.format(p=provider, g=g), 1)
                (out / f"wrapper_{ph}.tsv").write_text(text)
                (out / f"mkl_{ph}.tsv").write_text(probe_records(provider))
            flags = ["-I", "-O"] if self.optimize else ["-I"]
            r = subprocess.run([sys.executable, *flags, str(HERE / "wrapper_target.py"), str(out), str(root)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, exit_code, r.stdout + r.stderr)
            if exit_code == 0:
                verdict = (out / "wrapper_target.txt").read_text()
                self.assertTrue(verdict.startswith(verdict_prefix), verdict)
                self.assertIn(reason, verdict)
            else:
                self.assertIn(reason, r.stderr)

    def test_reader_rejects_tampered_records(self):
        def edit(pattern, replace):
            def f(text, provider, root):
                lines = text.split("\n")
                hit = next(i for i, line in enumerate(lines) if line.startswith(pattern))
                new = replace(lines[hit], provider, root)
                if new is None:
                    del lines[hit]
                else:
                    lines[hit] = new
                return "\n".join(lines)
            return f
        cases = [
            ("after", edit("wrapper\tdgemm_", lambda l, p, r: l.replace("libmwblas.so", "libmwblas2.so")), "wrapper path"),
            ("before", edit("provider\t", lambda l, p, r: l.rsplit("\t", 2)[0] + "\t1\t2"), "provider record"),
            ("after", edit("target\tddot_", lambda l, p, r: l.replace(str(p), str(r / "bin/glnxa64/libmwblas.so"))), "ddot_ provider target record"),
            ("after", edit("hop\tdgemm_", lambda l, p, r: l.replace("\t0\t", "\t1\t", 1)), "dgemm_ hop"),
            ("after", edit("slot\tdgeqrf_", lambda l, p, r: l.replace(str(r), "/elsewhere")), "slot outside MATLAB root"),
            ("before", edit("hop\tdpotrf_", lambda l, p, r: l.replace("jmp_slot", "jmp_rel32")), "dpotrf_ slot\n"),
            ("after", edit("entry\tdgemm_", lambda l, p, r: l.replace("r-xp", "rw-p")), "entry not executable"),
            ("after", edit("export\tddot_", lambda l, p, r: l.rsplit("\t", 1)[0] + "\t1"), "dispatch chain changed"),
            ("before", edit("wrapper\tdpotrf_", lambda l, p, r: l.rsplit("\t", 1)[0] + "\t1"), "wrapper identity changed"),
        ]
        deref_cases = [
            ("after", edit("vector\tdgemm_", lambda l, p, r: l.replace("\town", "\tforeign")), "vector is not the wrapper's own"),
            ("after", edit("vector\tddot_", lambda l, p, r: l.replace(str(r), "/elsewhere")), "vector outside MATLAB root"),
            ("after", edit("vector\tdgeqrf_", lambda l, p, r: l.replace("\t0\t", "\t1\t", 1)), "dgeqrf_ vector"),
            ("before", edit("vector\tdgemm_", lambda l, p, r: l.rsplit("\t", 1)[0] + "\tsomething"), "dgemm_ vector"),
            # a vector row after a hop that is not a double indirection
            ("after", edit("hop\tdgemm_", lambda l, p, r: l.replace("mov_rax_jmp_deref", "jmp_slot")), "dgemm_ vector\n"),
            # a second vector row for one hop
            ("after", edit("vector\tddot_", lambda l, p, r: l + "\n" + l), "ddot_ vector\n"),
            # a double indirection whose vector row is missing
            ("before", edit("vector\tdgeqrf_", lambda l, p, r: None), "dgeqrf_ vector count"),
        ]
        for phase, change, reason in cases:
            with self.subTest(reason=reason):
                self.tamper(phase, change, None, reason)
        for phase, change, reason in deref_cases:
            with self.subTest(reason=reason, shape="deref"):
                self.tamper(phase, change, None, reason, deref=True)
        for phase, change, reason in [
            ("before", edit("vector\tdpotrf_", lambda l, p, r: l + "\textra"), "vector record"),
        ]:
            with self.subTest(reason=reason, shape="deref"):
                self.tamper(phase, change, None, reason, exit_code=1, deref=True)
        for phase, change, reason in [
            ("after", edit("target\tdgemm_", lambda l, p, r: "bogus\t" + l), "unknown record"),
            ("before", edit("wrapper_target_end", lambda l, p, r: ""), "framing"),
        ]:
            with self.subTest(reason=reason):
                if reason == "framing":
                    self.tamper(phase, change, None, reason)
                else:
                    self.tamper(phase, change, None, reason, exit_code=1)


class WrapperTargetOptimizedTests(WrapperTargetTests):
    optimize = True


if __name__ == "__main__":
    unittest.main()
