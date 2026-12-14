function graph_session_clean(records, step, battery)
% The clean run of one battery step (gate/README.md, "Paired runs"; CPM V1433 run_v1433_clean.m): the battery
% step alone in its MATLAB process, with no warm-up, no MEX compile, no probe and no probe folder on the path.
% This file never names the gate's vendor folder. Around the battery it only records: entry.tsv first,
% session.json and receipt.tsv last. The probed run (graph_session_probed.m) runs the same battery call.
%   records  folder for this run's session records (gate/pair_gate.py made it)
%   step     the step's name, e.g. 'construct'; its records go to RECORDS/STEP
%   battery  a function handle that runs the battery step exactly as the ungated workflow's command did
assert(isa(battery,'function_handle'), 'GRAPH:session:battery', 'battery must be a function handle');
folder=graph_session_entry(records,'clean',step);
battery();
assert(maxNumCompThreads==1, 'GRAPH:session:threads', 'maxNumCompThreads changed during the battery');
assert(strcmp(getenv('OMP_NUM_THREADS'),'1') && strcmp(getenv('MKL_CBWR'),'COMPATIBLE'), ...
    'GRAPH:session:env', 'OMP_NUM_THREADS/MKL_CBWR changed during the battery');
session=struct('role','clean','step',step,'release',version,'blas',version('-blas'),'lapack',version('-lapack'), ...
    'matlabroot',matlabroot,'maxNumCompThreads',maxNumCompThreads,'run_id',getenv('GITHUB_RUN_ID'), ...
    'run_attempt',getenv('GITHUB_RUN_ATTEMPT'),'commit',getenv('GITHUB_SHA'),'job',getenv('GITHUB_JOB'));
f=fopen(fullfile(folder,'session.json'),'w'); assert(f>0, 'GRAPH:session:record', 'Cannot write session.json');
fprintf(f,'%s\n',jsonencode(session)); assert(fclose(f)==0, 'GRAPH:session:record', 'Cannot write session.json');
graph_session_receipt(folder,'clean');
end
