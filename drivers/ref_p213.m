function ref_p213(gvDir, copyDir, inDir, outDir, workDir, group)
% P2-13 battery (R2026b): GraphVar 2.03a's multislice community search, its compiled part and the matrices that it builds.
% Written only from the P2-13 battery design section 2, 3, 5 and 6 and from its rules for the results, not from any toolbox file.
% It calls GraphVar's own genlouvain_multislice and, for the sequences, GraphVar's own compiled group_handler. In some runs a function named
% group_handler stands in front on the path (drivers/p213/script, drivers/p213/record, the ones of the probe N4). GraphVar's files stay unchanged,
% and its own lines compute. This driver and the two stand-ins do no arithmetic on matrix values (tools/check_p213_static.py).
%   gvDir    the fetched GraphVar_2.03a          copyDir  holds p213_group_handler.mexa64, the byte copy the workflow made
%   inDir    the kit: p213.json and its .bin     workDir  a folder outside outDir for the words that are kept as a hash
%   group    gh, sp, ms, big, side: the kit's part of that name
%            bad: the calls of part bad without a kept matrix; overflow: those with one; unread: the sequences of part bad
% Appends to outDir/p213_<part>.jsonl one record per case, closed before the next case starts. outDir/started.tsv gets part and case before a case
% starts. Arrays of more than 4,096 words go to outDir/blobs as big-endian binary64. Seconds and peak memory go to outDir/timing.tsv only.
% Outputs of a sequence: gains (one per visit), numbering. Outputs of a call: labels (as the function returns them), after (the next four rand
% values), forced (1 if the search printed that it made its matrix symmetric). With a stand-in also num<L> (numbering at the end of level L) and
%   m0_rows, m0_counts, m0_words   row numbers, entries per column and words of the matrix of level 1; keep_b = 2: rows and words as hashes
%   nzmax, nnz                     per column of that matrix, as it was handed over
%   m1, m2, ...                    the matrix of each later level, in full
% An error is recorded as a text. It ends the group with an error after its last case, except in part bad, where it is a result.
global P213
here = fileparts(mfilename('fullpath'));
gvs = fullfile(gvDir, 'src');
D = struct('gv', gvDir, 'copy', copyDir, 'here', here, 'in', inDir, 'out', outDir, 'work', workDir, ...
    'script', fullfile(here, 'p213', 'script'), 'record', fullfile(here, 'p213', 'record'));
for f = {outDir, fullfile(outDir, 'blobs'), workDir}
    if ~isfolder(f{1}), mkdir(f{1}); end
end
warning('off', 'backtrace');
addpath(copyDir);
addpath(fullfile(gvs, 'gui', 'helper'), fullfile(gvs, 'ext', 'GenLouvain2.0'), fullfile(gvs, 'ext', 'GenLouvain2.0', 'privat'));
kit = jsondecode(fileread(fullfile(inDir, 'p213.json')));
switch group
    case {'gh', 'unread'}
        part = 'gh';
        if strcmp(group, 'unread'), part = 'bad'; end
        todo = kit.gh(strcmp({kit.gh.part}, part));
    case {'sp', 'ms', 'big', 'side'}
        todo = kit.runs(strcmp({kit.runs.part}, group));
    case 'bad'
        todo = kit.runs(strcmp({kit.runs.part}, 'bad') & [kit.runs.keep_b] == 0);
    case 'overflow'
        todo = kit.runs(strcmp({kit.runs.part}, 'bad') & [kit.runs.keep_b] > 0);
    otherwise
        error('p213:group', 'unknown group %s', group);
end
if isempty(todo), error('p213:group', 'the kit has nothing for group %s', group); end
failed = 0;
for k = 1:numel(todo)
    mark(D, todo(k));
    P213 = [];
    if isfield(todo, 'nodes')
        ok = one_sequence(D, todo(k));
    else
        ok = one_run(D, todo(k), kit.cases(strcmp({kit.cases.name}, todo(k).kit_case)));
    end
    if ~ok, failed = failed + 1; end
end
fprintf('group %s: %d cases, %d with an error\n', group, numel(todo), failed);
if failed && ~strcmp(todo(1).part, 'bad')
    error('p213:failed', '%d of %d cases of group %s ended with an error (see their records)', failed, numel(todo), group);
end
end

function ok = one_sequence(D, s)
% the compiled part, called directly: a numbering, one column per visit, the result
ok = true;
rec = struct('case', s.id, 'part', s.part, 'outputs', struct(), 'notes', struct());
use_standin(D, 'none');
rec.notes.handler_which = seen(D, 'group_handler');
V = numel(s.nodes);
gains = zeros(1, V);
t0 = tic;
try
    X = reshape(readwords(fullfile(D.in, s.file)), s.n, V);
    group_handler('assign', s.start(:));
    for k = 1:V
        c = X(:, k);
        if s.sparse, c = sparse(c); end
        gains(k) = group_handler('move', s.nodes(k), c);
    end
    rec.outputs.numbering = group_handler('return');
    rec.outputs.gains = gains;
catch err
    ok = false;
    rec = failure(D, rec, err);
end
timing(D, rec, toc(t0));
emit(D, rec, {});
end

function ok = one_run(D, r, c)
% one call of genlouvain_multislice
global P213
ok = true;
rec = struct('case', r.id, 'part', r.part, 'outputs', struct(), 'notes', struct());
use_standin(D, r.standin);
rec.notes.standin = r.standin;
rec.notes.handler_which = seen(D, 'group_handler');
rec.notes.genlouvain_which = seen(D, 'genlouvain');
rec.notes.multislice_which = seen(D, 'genlouvain_multislice');
P213 = struct('level', 0, 'keep_b', r.keep_b, 'plan', {{}}, 'm', [], 'passes', [], 'is_sparse', [], 'cols', {{}}, 'numbering', {{}});
if strcmp(r.standin, 'script')
    P213.plan = {c.plan1(:)};
    if ~isempty(c.plan2), P213.plan = {c.plan1(:), c.plan2(:)}; end
end
S = [];
txt = '';
t0 = tic;
try
    W = windows(readwords(fullfile(D.in, c.file)), c.N, c.T);
    rng(r.stream, 'twister');
    t0 = tic;
    txt = evalc('S = genlouvain_multislice(W{:});');
    after = rand(1, 4);
    timing(D, rec, toc(t0));
    rec.outputs.labels = S;
    rec.outputs.after = after;
    rec.outputs.forced = double(contains(txt, 'Forced symmetric'));
    if ~strcmp(r.standin, 'none'), rec = add_levels(rec, r); end
catch err
    ok = false;
    timing(D, rec, toc(t0));
    rec = failure(D, rec, err);
end
hashed = {};
if r.keep_b == 2, hashed = {'m0_rows', 'm0_words'}; end
emit(D, rec, hashed);
end

function rec = add_levels(rec, r)
% what the stand-in kept: one matrix and one numbering per level
global P213
rec.notes.level_nodes = P213.m;
rec.notes.level_passes = P213.passes;
rec.notes.level_sparse = P213.is_sparse;
for L = 1:P213.level
    rec.outputs.(sprintf('num%d', L)) = P213.numbering{L};
    if L == 1
        if r.keep_b, rec = first_matrix(rec, P213.cols{1}); end
    else
        J = [P213.cols{L}{:}];
        name = sprintf('m%d', L - 1);
        if ~isequal(size(J), [P213.m(L) P213.m(L)])
            error('p213:columns', '%s: %d x %d words kept for %d nodes', name, size(J, 1), size(J, 2), P213.m(L));
        end
        rec.outputs.(name) = J;
    end
    P213.cols{L} = {};
end
end

function rec = first_matrix(rec, cols)
% the entries of the columns in the order MATLAB lists them; nzmax and nnz of each column as it was handed over
n = numel(cols);
rows = cell(1, n);
words = cell(1, n);
counts = zeros(1, n);
room = zeros(1, n);
filled = zeros(1, n);
for k = 1:n
    room(k) = nzmax(cols{k});
    filled(k) = nnz(cols{k});
    [i, ~, v] = find(cols{k});
    rows{k} = i(:);
    words{k} = v(:);
    counts(k) = numel(i);
end
rec.outputs.m0_rows = vertcat(rows{:});
rec.outputs.m0_counts = counts;
rec.outputs.m0_words = vertcat(words{:});
rec.outputs.nzmax = room;
rec.outputs.nnz = filled;
end

function rec = failure(D, rec, err)
rec.error = sprintf('%s: %s', err.identifier, clean_path(err.message, D));
if ~isempty(err.stack), rec.notes.error_in = err.stack(1).name; end
end

function use_standin(D, which_one)
% puts one stand-in in front on the path, or none; functions that looked group_handler up before are cleared
on_path = strsplit(path, pathsep);
for f = {D.script, D.record}
    if any(strcmp(on_path, f{1})), rmpath(f{1}); end
end
if ~strcmp(which_one, 'none'), addpath(D.(which_one)); end
clear('genlouvain', 'genlouvain_multislice', 'group_handler', 'p213_group_handler');
rehash;
end

function W = windows(X, N, T)
A = reshape(X, N, N, T);
W = cell(1, T);
for w = 1:T
    W{w} = A(:, :, w);
end
end

function names = seen(D, f)
names = cellfun(@(p) clean_path(p, D), which(f, '-all'), 'UniformOutput', false);
end

function p = clean_path(p, D)
% no folder of the runner in a record
p = strrep(p, D.gv, '<GV>');
p = strrep(p, D.copy, '<COPY>');
p = strrep(p, D.here, '<DRV>');
end

function mark(D, r)
% part and case, on disk before the case starts
fid = fopen(fullfile(D.out, 'started.tsv'), 'a');
if fid < 0, error('p213:open', 'cannot write an output file'); end
fprintf(fid, '%s\t%s\n', r.part, r.id);
fclose(fid);
end

function timing(D, rec, secs)
% seconds of the call and the peak memory of this MATLAB process so far, outside the compared outputs
kb = 'unknown';
tok = regexp(fileread('/proc/self/status'), 'VmHWM:\s*(\d+)\s*kB', 'tokens', 'once');
if ~isempty(tok), kb = tok{1}; end
fid = fopen(fullfile(D.out, 'timing.tsv'), 'a');
fprintf(fid, '%s\t%s\t%.3f\t%s\n', rec.part, rec.case, secs, kb);
fclose(fid);
end

function X = readwords(f)
fid = fopen(f, 'r', 'ieee-be');
if fid < 0, error('p213:open', 'cannot open an input file'); end
X = fread(fid, Inf, 'double=>double');
fclose(fid);
end

function writewords(f, v)
fid = fopen(f, 'w', 'ieee-be');
if fid < 0, error('p213:open', 'cannot write an output file'); end
fwrite(fid, v, 'double');
fclose(fid);
end

function emit(D, rec, hashed)
% one line, closed before the next case; words that are kept as a hash go to workDir, where the workflow hashes them
names = fieldnames(rec.outputs);
for k = 1:numel(names)
    v = full(double(rec.outputs.(names{k})));
    if any(strcmp(names{k}, hashed))
        file = sprintf('%s_%s.bin', rec.case, names{k});
        writewords(fullfile(D.work, file), v);
        rec.outputs.(names{k}) = struct('size', size(v), 'hash_only', file);
    else
        rec.outputs.(names{k}) = enc(D, v, sprintf('%s__%s.bin', rec.case, names{k}));
    end
end
fid = fopen(fullfile(D.out, ['p213_' rec.part '.jsonl']), 'a');
if fid < 0, error('p213:open', 'cannot write an output file'); end
fprintf(fid, '%s\n', jsonencode(rec));
fclose(fid);
end

function s = enc(D, v, blob)
% size and words; more than 4,096 words go to a file
if numel(v) > 4096
    writewords(fullfile(D.out, 'blobs', blob), v);
    s = struct('size', size(v), 'blob', blob);
elseif isempty(v)
    s = struct('size', size(v), 'hex', {{}});
else
    s = struct('size', size(v), 'hex', {cellstr(num2hex(v(:)))'});
end
end
