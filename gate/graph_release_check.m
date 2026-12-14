function expected=graph_release_check()
% In-process check of the MATLAB release string: refuse this session unless version() is exactly the version
% row of gate/pins.tsv. Every gated MATLAB session calls it before anything is computed, the battery's own
% sessions included (first thing in the command line, then rmpath). It reads one file and calls version();
% nothing numeric runs, so the battery computes exactly what it computed before.
assert(exist('OCTAVE_VERSION','builtin')==0, 'GRAPH:gate:octave', 'Octave never certifies');
expected='';
lines=strsplit(fileread(fullfile(fileparts(mfilename('fullpath')),'pins.tsv')),newline);
for k=1:numel(lines)
    row=strsplit(lines{k},char(9),'CollapseDelimiters',false);
    if numel(row)==2 && strcmp(row{1},'version')
        assert(isempty(expected), 'GRAPH:gate:pins', 'Two version rows in pins.tsv');
        expected=row{2};
    end
end
assert(~isempty(expected), 'GRAPH:gate:pins', 'No version row in pins.tsv');
assert(strcmp(version,expected), 'GRAPH:gate:version', 'MATLAB %s is not the pinned %s', version, expected);
end
