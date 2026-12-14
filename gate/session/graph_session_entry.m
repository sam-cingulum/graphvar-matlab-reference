function folder=graph_session_entry(records, role, step)
% First act of every paired-run session (gate/README.md, "Paired runs"), clean and probed alike: the CPM
% capture_entry.m/clean_entry.m of V1433, for the graph harness. It makes RECORDS/STEP and writes entry.tsv:
% the process's argv census (flag counts only, never an argument's text), the INITIAL environment of this
% process (/proc/self/environ: MKL_NUM_THREADS=1, OMP_NUM_THREADS=1, MKL_CBWR=COMPATIBLE exactly), the current
% values (OMP_NUM_THREADS and MKL_CBWR exact; MKL_NUM_THREADS recorded only, because MATLAB clears it; Sam,
% 29 Nov 2026), and maxNumCompThreads, which must be 1. It refuses Octave and shadowed built-ins. It computes
% nothing numeric, so it can't change a battery word; gate/pair_gate.py judges the file.
assert(exist('OCTAVE_VERSION','builtin')==0, 'GRAPH:session:octave', 'Octave never certifies');
assert(ischar(role) && any(strcmp(role,{'clean','probed'})), 'GRAPH:session:role', 'role must be clean or probed');
assert(ischar(step) && ~isempty(regexp(step,'^[a-z][a-z0-9_]{0,31}$','once')), 'GRAPH:session:step', ...
    'step must be a short lower-case name');
assert(ischar(records) && exist(records,'dir')==7, 'GRAPH:session:records', 'records folder %s is missing', records);
folder=fullfile(records,step);
assert(~exist(folder,'file'), 'GRAPH:session:exists', 'session %s/%s already ran', role, step);
for fn={'mtimes','mldivide','chol','qr','dot','eig','svd','sum','sort','rng','randperm'}
    w=which(fn{1});
    assert(startsWith(w,matlabroot) || contains(w,'built-in'), 'GRAPH:session:shadow', '%s is shadowed by %s', fn{1}, w);
end
mkdir(folder);
cmdline_status='OK'; argv={};
fid=fopen('/proc/self/cmdline','rb');
if fid<0
    cmdline_status='UNREADABLE';
else
    cmdline=fread(fid,Inf,'*uint8').'; fclose(fid);
    if isempty(cmdline) || cmdline(end)~=0
        cmdline_status='MALFORMED';
    else
        argv=strsplit(char(cmdline(1:end-1)),char(0),'CollapseDelimiters',false);
        if isempty(argv{1}); cmdline_status='NO_EXECUTABLE'; end
        argv=argv(2:end);
    end
end
flags={'-singleCompThread','-batch','-r','-nodesktop','-nosplash','-noAppIcon', ...
    '-nojvm','-nodisplay','-logfile','-sd','-useStartupFolderPref','-softwareopengl'};
counts=zeros(1,numel(flags));
for j=1:numel(flags); counts(j)=sum(strcmp(argv,flags{j})); end
keys={'MKL_NUM_THREADS','OMP_NUM_THREADS','MKL_CBWR'};
expected={'1','1','COMPATIBLE'};
fid=fopen('/proc/self/environ','rb'); assert(fid>=0, 'GRAPH:session:environ', 'Initial process environment unavailable');
raw=char(fread(fid,Inf,'*uint8').'); fclose(fid);
parts=strsplit(raw,char(0));
initial=repmat({'<missing>'},1,3); current=cell(1,3);
for j=1:3
    found=parts(startsWith(parts,[keys{j},'=']));
    if isscalar(found); initial{j}=found{1}(numel(keys{j})+2:end); elseif numel(found)>1; initial{j}='<duplicate>'; end
    current{j}=getenv(keys{j});
end
% Record values only as hex, so no value can break the file's rows.
hex=@(s) sprintf('%02x',uint8(s));   % '' for an empty value (MATLAB clears MKL_NUM_THREADS)
threads=maxNumCompThreads;
fid=fopen(fullfile(folder,'entry.tsv'),'w'); assert(fid>=0, 'GRAPH:session:record', 'Cannot write entry.tsv');
fprintf(fid,'entry\tv1\nrole\t%s\nstep\t%s\ncmdline\t%s\nargc\t%d\n',role,step,cmdline_status,numel(argv)+1);
for j=1:numel(flags); fprintf(fid,'flag\t%s\t%d\n',flags{j},counts(j)); end
fprintf(fid,'other\t%d\n',numel(argv)-sum(counts));
for j=1:3; fprintf(fid,'initial\t%s\t%s\n',keys{j},hex(initial{j})); end
for j=1:3; fprintf(fid,'current\t%s\t%s\n',keys{j},hex(current{j})); end
fprintf(fid,'threads\t%d\nentry_end\n',threads);
assert(fclose(fid)==0, 'GRAPH:session:record', 'Cannot write entry.tsv');
assert(strcmp(cmdline_status,'OK'), 'GRAPH:session:argv', 'MATLAB process command line %s', cmdline_status);
assert(isequal(initial,expected), 'GRAPH:session:environ', 'Initial MATLAB process environment is not 1/1/COMPATIBLE');
assert(isequal(current(2:3),expected(2:3)), 'GRAPH:session:environ', 'Current OMP_NUM_THREADS/MKL_CBWR changed');
assert(threads==1, 'GRAPH:session:threads', 'maxNumCompThreads is %d at session entry', threads);
assert(counts(2)==1 && counts(3)==0, 'GRAPH:session:argv', 'Exactly one -batch and no -r are required');
end
