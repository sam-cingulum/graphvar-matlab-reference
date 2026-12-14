function graph_session_receipt(folder, role)
% Last act of every paired-run session: this MATLAB process's own record (the CPM run_receipt.m of V1433, for
% the graph harness). Both runs call it after the battery and after session.json, so it can't affect a result.
% It sets nothing and loads, compiles or calls no probe. It records the process (id and start time, from
% /proc/self/stat), the release, the argv flag counts (never an argument's text), how many session probe
% folders MATLAB's tempdir holds, whether one is on the path, the gate/open probe folders (record only), and the
% functions and MEX files loaded or mapped. gate/pair_gate.py judges it: a clean run must show no probe at all.
fid=fopen('/proc/self/stat','rb'); assert(fid>=0, 'GRAPH:session:stat', 'Process stat unavailable');
stat=strtrim(char(fread(fid,Inf,'*uint8').')); fclose(fid);
fid=fopen('/proc/self/cmdline','rb'); assert(fid>=0, 'GRAPH:session:argv', 'Process command line unavailable');
cmdline=fread(fid,Inf,'*uint8').'; fclose(fid);
assert(~isempty(cmdline) && cmdline(end)==0, 'GRAPH:session:argv', 'Process command line malformed');
argv=strsplit(char(cmdline(1:end-1)),char(0),'CollapseDelimiters',false);
argv=argv(2:end);
flags={'-singleCompThread','-batch','-r','-nodesktop','-nosplash','-noAppIcon', ...
    '-nojvm','-nodisplay','-logfile','-sd','-useStartupFolderPref','-softwareopengl'};
counts=zeros(1,numel(flags));
for j=1:numel(flags); counts(j)=sum(strcmp(argv,flags{j})); end
fid=fopen('/proc/self/maps','rb'); assert(fid>=0, 'GRAPH:session:maps', 'Process maps unavailable');
maps=char(fread(fid,Inf,'*uint8').'); fclose(fid);
mapped=unique(regexp(maps,'[^/\n]+\.mexa64(?=\s|$)','match'));
folders=dir(fullfile(tempdir,'graph_session_*_effective_mkl_probe'));
gate_folders=dir(fullfile(tempdir,'graph_gate_probe_*'));
[loaded_m,loaded_mex]=inmem;
fid=fopen(fullfile(folder,'receipt.tsv'),'w'); assert(fid>=0, 'GRAPH:session:record', 'Cannot write receipt.tsv');
fprintf(fid,'receipt\tv1\nrole\t%s\nstat\t%s\nrelease\t%s\ncmdline\tOK\nargc\t%d\n',role,stat,version,numel(argv)+1);
for j=1:numel(flags); fprintf(fid,'flag\t%s\t%d\n',flags{j},counts(j)); end
fprintf(fid,'other\t%d\n',numel(argv)-sum(counts));
fprintf(fid,'probe_dirs\t%d\nprobe_on_path\t%d\ngate_probe_dirs\t%d\n',numel(folders), ...
    contains(path,'_effective_mkl_probe'),numel(gate_folders));
for j=1:numel(loaded_m); fprintf(fid,'loaded_m\t%s\n',loaded_m{j}); end
for j=1:numel(loaded_mex); fprintf(fid,'loaded_mex\t%s\n',loaded_mex{j}); end
for j=1:numel(mapped); fprintf(fid,'mapped_mex\t%s\n',mapped{j}); end
fprintf(fid,'receipt_end\n');
assert(fclose(fid)==0, 'GRAPH:session:record', 'Cannot write receipt.tsv');
end
