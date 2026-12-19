function varargout = g3_record(cmd, varargin)
% G3 battery driver (P2-10 section 8, the record; P2-11 section 3.6 items 1 to 7). Follows the spec wording only. The record writer:
%   r = g3_record('new', caseId, part)                 an empty record: case, part, outputs, notes
%   g3_record('emit', out, outDir, rec)                appends one JSON line to out; an output array of more than 4,096 words goes to
%                                                      outDir/blobs as big-endian binary64 (P2-10 section 8: words are big-endian binary64)
%   s = g3_record('enc', outDir, v, caseId, fld)       a stored variable: class, size and words (a cell element by element, column-major)
%   f = g3_record('collect', outDir, wd, jobId)        every file under wd/results/default/GraphVars: name, then every variable encoded; a blob
%                                                      of such a variable is named <jobId>__<file>__<variable>.bin (the job id is in every blob name)
%   g3_record('blobs_reset')                           forget the blob names written so far (ref_g3 calls it once, before the part's first record)
%   s = g3_record('errs', err)                         identifier, message (first 600 characters) and the top stack entry
%   t = g3_record('clip', t, n)                        the first n characters
%   t = g3_record('read', file)                        the text of a file, '' if absent
%   lg = g3_record('log', L)                           the wrapper log with every after (four words) as 16-hex text
%   kb = g3_record('peak')                             VmHWM of this MATLAB process in kB from /proc/self/status ('unknown' if unreadable)
%   g3_record('timing', role, part, job, seconds)      appends G3<TAB>role<TAB>part<TAB>job<TAB>seconds<TAB>VmHWM kB to
%                                                      results/session/timing/<role>.tsv and prints it (outside the compared outputs)
%   p = g3_record('path', p, ctx)                      a file path with the runner's folders replaced by <GV>, <BCT>, <DRV>, <MATLABROOT>, so that no
%                                                      runner path is in a record (the form of part_env's clean_path)
% Lead ruling E2 (19 Dec): the per-job seconds and VmHWM go ONLY to the timing file, never into a record of results/g3. 'peak' is for
% the timing line alone: no record field may be assigned from it, from toc, tic, clock, now, datetime or cputime (tools/check_g3_static.py).
switch cmd
    case 'new'
        varargout{1} = struct('case', varargin{1}, 'part', varargin{2}, 'outputs', struct(), 'notes', struct());
    case 'emit'
        emit(varargin{:});
    case 'enc'
        varargout{1} = enc(varargin{:});
    case 'collect'
        varargout{1} = collect(varargin{:});
    case 'blobs_reset'
        seen_blob('reset', '');
    case 'errs'
        varargout{1} = errs(varargin{1});
    case 'clip'
        varargout{1} = clip(varargin{:});
    case 'read'
        varargout{1} = read_safe(varargin{1});
    case 'log'
        varargout{1} = fixlog(varargin{1});
    case 'peak'
        varargout{1} = peak_kb();
    case 'timing'
        timing(varargin{:});
    case 'path'
        varargout{1} = clean_runner_path(varargin{:});
    otherwise
        error('g3:record:cmd', 'g3_record: unknown command %s', cmd);
end
end

function emit(out, outDir, rec)
f = fieldnames(rec.outputs);
o2 = struct();
for i = 1:numel(f)
    o2.(f{i}) = enc_plain(rec.outputs.(f{i}), outDir, rec.case, f{i});
end
rec.outputs = o2;
fid = fopen(out, 'a');
fprintf(fid, '%s\n', jsonencode(rec));
fclose(fid);
end

function s = enc_plain(v, outDir, caseId, fld)
v = double(v);
if numel(v) > 4096
    if ~isfolder(fullfile(outDir, 'blobs')), mkdir(fullfile(outDir, 'blobs')); end
    name = sprintf('%s__%s.bin', regexprep(caseId, '[^A-Za-z0-9_-]', '_'), fld);
    % Every blob name in a part's results tree is written once. A second write under the same name would overwrite the first job's
    % words and leave two records pointing at one file (the kit smoke, 20 Dec: 64 items of F10-D268-var, F10-D268-sd and F6-random-268).
    if seen_blob('add', name)
        error('g3:record:blob_twice', 'the blob name %s is written twice in this run (case %s, field %s)', name, caseId, fld);
    end
    fid = fopen(fullfile(outDir, 'blobs', name), 'w', 'ieee-be');
    fwrite(fid, v(:), 'double');
    fclose(fid);
    s = struct('size', size(v), 'blob', name);
elseif isempty(v)
    s = struct('size', size(v), 'hex', {{}});
else
    s = struct('size', size(v), 'hex', {cellstr(num2hex(v(:)))'});
end
end

function tf = seen_blob(cmd, name)
% The blob names written in this MATLAB session since the last reset. 'add' returns true when NAME was already there (and then does not add it).
persistent names
if isempty(names), names = containers.Map('KeyType', 'char', 'ValueType', 'logical'); end
tf = false;
switch cmd
    case 'reset'
        names = containers.Map('KeyType', 'char', 'ValueType', 'logical');
    case 'add'
        tf = isKey(names, name);
        if ~tf, names(name) = true; end
end
end

function s = enc(outDir, v, caseId, fld)
s = struct('class', class(v), 'size', size(v));
if iscell(v)
    c = cell(1, numel(v));
    for k = 1:numel(v)
        c{k} = enc(outDir, v{k}, caseId, sprintf('%s_%d', fld, k));
    end
    s.cells = c;
elseif isnumeric(v) || islogical(v)
    s.words = enc_plain(v, outDir, caseId, fld);
elseif ischar(v)
    s.text = v;
else
    s.other = 1;
end
end

function f = collect(outDir, wd, jobId)
% A stored variable's blob is named after the job as well as the file: the same GraphVars file name (an RES_ or GV_ name the
% driver does not choose) turns up in several jobs of a run, and a blob named from the file alone was overwritten by the next job.
d = dir(fullfile(wd, 'results', 'default', 'GraphVars', '*'));
d = d(~[d.isdir]);
[~, ord] = sort({d.name});
d = d(ord);
f = {};
for k = 1:numel(d)
    e = struct('name', d(k).name, 'bytes_nonzero', double(d(k).bytes > 0));
    try
        S = load(fullfile(d(k).folder, d(k).name));
        fn = fieldnames(S);
        e.vars = fn';
        for j = 1:numel(fn)
            e.(['v_' fn{j}]) = enc(outDir, S.(fn{j}), [jobId '__' d(k).name], fn{j});
        end
    catch err
        e.error = errs(err);
    end
    f{end + 1} = e; %#ok<AGROW>
end
end

function s = errs(err)
s = struct('identifier', err.identifier, 'message', clip(err.message, 600));
if ~isempty(err.stack)
    st = err.stack(1);
    s.top = sprintf('%s:%d', st.name, st.line);
end
end

function t = clip(t, n)
if numel(t) > n, t = t(1:n); end
end

function t = read_safe(f)
if isfile(f), t = fileread(f); else, t = ''; end
end

function lg = fixlog(L)
lg = {};
for k = 1:numel(L)
    e = L{k};
    if ~isempty(e.after), e.after = cellstr(num2hex(e.after))'; end
    lg{end + 1} = e; %#ok<AGROW>
end
end

function kb = peak_kb()
kb = 'unknown';
try
    tok = regexp(fileread('/proc/self/status'), 'VmHWM:\s*(\d+)\s*kB', 'tokens', 'once');
    if ~isempty(tok), kb = tok{1}; end
catch
end
end

function p = clean_runner_path(p, ctx)
if ~ischar(p) || isempty(p), return; end
p = strrep(p, strip_sep(ctx.gv), '<GV>');
p = strrep(p, strip_sep(ctx.bct), '<BCT>');
p = strrep(p, fileparts(ctx.D.g3), '<DRV>');
p = strrep(p, matlabroot, '<MATLABROOT>');
end

function s = strip_sep(s)
while numel(s) > 1 && (s(end) == '/' || s(end) == '\')
    s = s(1:end - 1);
end
end

function timing(role, part, job, seconds)
d = fullfile('results', 'session', 'timing');
if ~isfolder(d), mkdir(d); end
line = sprintf('G3\t%s\t%s\t%s\t%.3f\t%s', role, part, job, seconds, peak_kb());
fid = fopen(fullfile(d, [role '.tsv']), 'a');
fprintf(fid, '%s\n', line);
fclose(fid);
fprintf('%s\n', line);
end
