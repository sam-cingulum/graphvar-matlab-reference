function graph_session_probed(records, step, battery)
% The probed run of one battery step (gate/README.md, "Required for every firstblind" 1 and 2; CPM V1433
% run_v1433.m): warm-up, the CPM effective-MKL probe and wrapper-target proof, the battery, then the probes and
% the warm-up again, all in ONE MATLAB process, the battery's own. The clean run (graph_session_clean.m) runs
% the same battery call with none of this; gate/pair_gate.py requires the two runs' outputs to be equal bytes and
% judges these probe records with the same CPM validator and reader as gate/open and gate/close.
%   records  folder for this run's session records (gate/pair_gate.py made it)
%   step     the step's name, e.g. 'construct'; its records go to RECORDS/STEP
%   battery  a function handle that runs the battery step exactly as the ungated workflow's command did
% The battery sees the clean run's MATLAB path. The gate's vendor folder and the probe folder are on the path only for
% the probes: both are taken off just before battery() (the path must then equal the path at entry, byte for byte,
% or the session stops: GRAPH:session:path) and put back after it, for the closing probes. A battery that records its
% path (G3's g3-env0) then describes the same path in both runs; gate/pair_gate.py compares those records.
assert(isa(battery,'function_handle'), 'GRAPH:session:battery', 'battery must be a function handle');
entry_path=path;   % before any addpath of this file; graph_session_entry does not touch the path
folder=graph_session_entry(records,'probed',step);
vendor=fullfile(fileparts(fileparts(mfilename('fullpath'))),'vendor');
addpath(vendor);
assert(strcmp(which('effective_warmup'),fullfile(vendor,'effective_warmup.m')), 'GRAPH:session:shadow', 'effective_warmup is shadowed');
assert(strcmp(which('check_effective_mkl'),fullfile(vendor,'check_effective_mkl.m')), 'GRAPH:session:shadow', 'check_effective_mkl is shadowed');
% Warm-up first, before the probes are compiled or called: MATLAB maps mkl.so lazily, and the wrappers fill their
% dispatch vectors at the first call of each entry point (CPM V1433 order).
effective_warmup(fullfile(folder,'warmup_before.bin'));
probe_dir=fullfile(tempdir,['graph_session_' step '_effective_mkl_probe']);
assert(~exist(probe_dir,'file'), 'GRAPH:session:probe', 'probe folder %s already exists', probe_dir);
mkdir(probe_dir);
mex('-R2018a','-ldl','-outdir',probe_dir,'-output','mkl_probe',fullfile(vendor,'mkl_probe.c'));
mex('-R2018a','-ldl','-outdir',probe_dir,'-output','wrapper_target',fullfile(vendor,'wrapper_target.c'));
addpath(probe_dir);
assert(strcmp(which('mkl_probe'),fullfile(probe_dir,['mkl_probe.' mexext])), 'GRAPH:session:shadow', 'Unexpected MKL probe');
assert(strcmp(which('wrapper_target'),fullfile(probe_dir,['wrapper_target.' mexext])), 'GRAPH:session:shadow', 'Unexpected wrapper-target probe');
mkl_probe(matlabroot,fullfile(folder,'mkl_before.tsv'));
[provider_before,dynamic_before]=check_effective_mkl(fullfile(folder,'mkl_before.tsv'));
wrapper_target(matlabroot,provider_before,fullfile(folder,'wrapper_before.tsv'));
assert(maxNumCompThreads==1, 'GRAPH:session:threads', 'maxNumCompThreads is not 1 before the battery');
rmpath(probe_dir); rmpath(vendor);
assert(strcmp(path,entry_path), 'GRAPH:session:path', 'The MATLAB path at the battery is not the path at session entry');
battery();
assert(maxNumCompThreads==1, 'GRAPH:session:threads', 'maxNumCompThreads changed during the battery');
assert(strcmp(getenv('OMP_NUM_THREADS'),'1') && strcmp(getenv('MKL_CBWR'),'COMPATIBLE'), ...
    'GRAPH:session:env', 'OMP_NUM_THREADS/MKL_CBWR changed during the battery');
% The probes come back to the front of the path (the battery may have added folders of its own), and none of the four
% tools may be shadowed before the closing probes run.
addpath(vendor); addpath(probe_dir);
assert(strcmp(which('effective_warmup'),fullfile(vendor,'effective_warmup.m')), 'GRAPH:session:shadow', 'effective_warmup is shadowed after the battery');
assert(strcmp(which('check_effective_mkl'),fullfile(vendor,'check_effective_mkl.m')), 'GRAPH:session:shadow', 'check_effective_mkl is shadowed after the battery');
assert(strcmp(which('mkl_probe'),fullfile(probe_dir,['mkl_probe.' mexext])), 'GRAPH:session:shadow', 'Unexpected MKL probe after the battery');
assert(strcmp(which('wrapper_target'),fullfile(probe_dir,['wrapper_target.' mexext])), 'GRAPH:session:shadow', 'Unexpected wrapper-target probe after the battery');
mkl_probe(matlabroot,fullfile(folder,'mkl_after.tsv'));
[provider_after,dynamic_after]=check_effective_mkl(fullfile(folder,'mkl_after.tsv'));
wrapper_target(matlabroot,provider_after,fullfile(folder,'wrapper_after.tsv'));
effective_warmup(fullfile(folder,'warmup_after.bin'));
assert(strcmp(dynamic_before,dynamic_after), 'GRAPH:session:mkl', 'MKL dynamic flag changed during the battery');
assert(strcmp(provider_before,provider_after), 'GRAPH:session:mkl', 'Effective MKL provider changed during the battery');
session=struct('role','probed','step',step,'release',version,'blas',version('-blas'),'lapack',version('-lapack'), ...
    'matlabroot',matlabroot,'maxNumCompThreads',maxNumCompThreads,'run_id',getenv('GITHUB_RUN_ID'), ...
    'run_attempt',getenv('GITHUB_RUN_ATTEMPT'),'commit',getenv('GITHUB_SHA'),'job',getenv('GITHUB_JOB'), ...
    'provider',provider_before,'dynamic',dynamic_before);
f=fopen(fullfile(folder,'session.json'),'w'); assert(f>0, 'GRAPH:session:record', 'Cannot write session.json');
fprintf(f,'%s\n',jsonencode(session)); assert(fclose(f)==0, 'GRAPH:session:record', 'Cannot write session.json');
graph_session_receipt(folder,'probed');
end
