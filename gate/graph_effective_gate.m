function graph_effective_gate(phase, out)
% Effective-MKL gate of the graph harness, in a MATLAB session of its own. The gated workflows run it once
% before the battery ('before', from gate/open) and once after it ('after', from gate/close). Each session is
% launched exactly as the batteries' sessions are: matlab-actions/run-command at the pinned SHA, the job's
% environment, and maxNumCompThreads(1) first. The battery sessions themselves are not touched: nothing here
% runs inside them, so no battery computes anything differently.
%
% In this session, in order (the CPM harness's V1433 order, without the battery between the probes):
%   1. refuse Octave, a MATLAB other than the pinned version (gate/pins.tsv), a thread limit other than 1,
%      and OMP_NUM_THREADS / MKL_CBWR other than the job's 1 / COMPATIBLE;
%   2. a fixed BLAS/LAPACK warm-up (vendor/effective_warmup.m), so MATLAB has mapped mkl.so; its 42,085 result
%      words are written to warmup_<phase>.bin and gate/close requires the two sessions' files to be equal;
%   3. compile the CPM probe (vendor/mkl_probe.c, byte for byte) as a MEX file and call it: getters only, on
%      the mkl.so this process has loaded, with an in-process SHA-256 of that file (mkl_<phase>.tsv);
%   4. the CPM early stop (vendor/check_effective_mkl.m): one mapped provider, thread getters 1, MKL_CBWR_Get
%      BRANCH and ALL = AUTO (2), the pinned MKL version string; an error ends the session and the job;
%   5. the CPM wrapper-target proof (vendor/wrapper_target.c, byte for byte, compiled as a MEX file): follows
%      dgemm_/ddot_ in libmwblas.so and dgeqrf_/dpotrf_ in libmwlapack.so, read only, to the code they
%      dispatch to (wrapper_<phase>.tsv). The warm-up in step 2 is what fills the wrappers' dispatch vectors.
% gate/pins.py then judges the records with the CPM validator and the CPM wrapper-target reader against the
% pins file (backend rule WRAPPER_TO_PROVIDER, Sam's CPM rule of 30 Nov 2026).
assert(ischar(phase) && any(strcmp(phase,{'before','after'})), 'GRAPH:gate:phase', 'phase must be before or after');
here=fileparts(mfilename('fullpath'));
assert(strcmp(which('graph_release_check'),fullfile(here,'graph_release_check.m')), 'GRAPH:gate:shadow', 'graph_release_check is shadowed');
graph_release_check();
maxNumCompThreads(1);
assert(maxNumCompThreads==1, 'GRAPH:gate:threads', 'maxNumCompThreads is %d', maxNumCompThreads);
assert(strcmp(getenv('OMP_NUM_THREADS'),'1') && strcmp(getenv('MKL_CBWR'),'COMPATIBLE'), ...
    'GRAPH:gate:env', 'OMP_NUM_THREADS=%s MKL_CBWR=%s', getenv('OMP_NUM_THREADS'), getenv('MKL_CBWR'));
for fn={'mtimes','mldivide','chol','qr','dot','eig','svd','sum','sort','rng','randperm'}
    w=which(fn{1});
    assert(startsWith(w,matlabroot) || contains(w,'built-in'), 'GRAPH:gate:shadow', '%s is shadowed by %s', fn{1}, w);
end
if ~exist(out,'dir'); mkdir(out); end
vendor=fullfile(here,'vendor');
addpath(vendor);
cleanup=onCleanup(@() rmpath(vendor));
assert(strcmp(which('effective_warmup'),fullfile(vendor,'effective_warmup.m')), 'GRAPH:gate:shadow', 'effective_warmup is shadowed');
assert(strcmp(which('check_effective_mkl'),fullfile(vendor,'check_effective_mkl.m')), 'GRAPH:gate:shadow', 'check_effective_mkl is shadowed');
effective_warmup(fullfile(out,['warmup_' phase '.bin']));
probe_dir=fullfile(tempdir,['graph_gate_probe_' phase]);
if ~exist(probe_dir,'dir'); mkdir(probe_dir); end
mex('-R2018a','-ldl','-outdir',probe_dir,'-output','mkl_probe',fullfile(vendor,'mkl_probe.c'));
mex('-R2018a','-ldl','-outdir',probe_dir,'-output','wrapper_target',fullfile(vendor,'wrapper_target.c'));
addpath(probe_dir);
cleanup_probe=onCleanup(@() rmpath(probe_dir));
assert(strcmp(which('mkl_probe'),fullfile(probe_dir,['mkl_probe.' mexext])), 'GRAPH:gate:shadow', 'Unexpected MKL probe');
assert(strcmp(which('wrapper_target'),fullfile(probe_dir,['wrapper_target.' mexext])), 'GRAPH:gate:shadow', 'Unexpected wrapper-target probe');
record=fullfile(out,['mkl_' phase '.tsv']);
wrappers=fullfile(out,['wrapper_' phase '.tsv']);
assert(~exist(record,'file') && ~exist(wrappers,'file'), 'GRAPH:gate:record', 'gate records of phase %s already exist', phase);
mkl_probe(matlabroot, record);
[provider,dynamic]=check_effective_mkl(record);
wrapper_target(matlabroot, provider, wrappers);
session=struct('phase',phase,'release',version,'blas',version('-blas'),'lapack',version('-lapack'), ...
    'matlabroot',matlabroot,'provider',provider,'dynamic',dynamic,'maxNumCompThreads',maxNumCompThreads, ...
    'MKL_NUM_THREADS_getenv_record_only',getenv('MKL_NUM_THREADS'),'OMP_NUM_THREADS',getenv('OMP_NUM_THREADS'), ...
    'MKL_CBWR_label',getenv('MKL_CBWR'),'run_id',getenv('GITHUB_RUN_ID'),'run_attempt',getenv('GITHUB_RUN_ATTEMPT'), ...
    'commit',getenv('GITHUB_SHA'),'job',getenv('GITHUB_JOB'));
f=fopen(fullfile(out,['session_' phase '.json']),'w'); assert(f>0);
fprintf(f,'%s\n',jsonencode(session)); fclose(f);
fprintf('graph effective-MKL gate (%s): %s, provider %s, dynamic %s\n', phase, version, provider, dynamic);
end
