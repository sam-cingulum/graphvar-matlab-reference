"""Copies of the CPM wrapper-target suite's mock-object fixtures, for gate/tests/test_gate.py.

Copied verbatim from gate/vendor/test_wrapper_target.py (itself a byte copy of the CPM harness's
Cingulum_Yale_MATLAB_Online/wrapper_target_v1/test_wrapper_target.py at 20a0fbb): CC, PROVIDER, OTHER,
real_wrapper, open_provider, fill_each, MAIN and Build. They are copied, not imported, because that suite does not
compile on Python 3.10 (one f-string in deref_wrapper, which the gate does not use), and ubuntu-22.04 runs the gate
under Python 3.10. test_gate.py checks that each copied block is still verbatim in the vendored suite.
The only change: Build's source_dir has no default (the suite's default is its own directory).
"""
import pathlib
import subprocess

CC = ["cc", "-Wall", "-Wextra", "-Werror"]

PROVIDER = """int dgemm_(void){return 11;} int ddot_(void){return 12;}
int dgeqrf_(void){return 13;} int dpotrf_(void){return 14;}
int mkl_impl_dgemm(void){return 21;} int mkl_impl_ddot(void){return 22;}
int mkl_impl_dgeqrf(void){return 23;} int mkl_impl_dpotrf(void){return 24;}
"""

OTHER = PROVIDER.replace("return 1", "return 3").replace("return 2", "return 4")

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
    def __init__(self, base, source_dir, cflags=()):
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

