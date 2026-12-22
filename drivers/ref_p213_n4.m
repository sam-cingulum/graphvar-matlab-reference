function ref_p213_n4(gvDir, copyDir, inDir, outDir, workDir, part)
% P2-13 probe N4 (R2026b): the matrix that GraphVar 2.03a's multislice community search builds when it merges communities.
% Written only from the P2-13 battery design sections 1 and 2, not from any toolbox file. A probe: it is scored against nothing.
% It calls GraphVar's own genlouvain_multislice (or, for the two small matrices, genlouvain) with one of two functions named group_handler in
% front on the path (drivers/p213/script, drivers/p213/record). GraphVar's files stay unchanged, and its own line computes the merge. This driver
% and the two stand-ins do no arithmetic on matrix values (tools/check_p213_n4_static.py).
%   gvDir    the fetched GraphVar_2.03a          copyDir  holds p213_group_handler.mexa64, the byte copy the workflow made
%   inDir    the kit of tools/gen_p213_n4.py     workDir  a folder outside outDir for the one matrix that is kept as a hash
%   part     script (12 runs), rec (3 runs), big (1 run)
% Writes outDir/p213n4_<part>.jsonl, one record per run; arrays of more than 4,096 words go to outDir/blobs as big-endian binary64. Seconds and
% peak memory go to outDir/timing.tsv only.
% Outputs of a record: labels (as the function returns them), after (the next four rand values), forced (1 if the search printed that it made its
% matrix symmetric), q (second output, small matrices only), num<L> (numbering at the end of level L), and the matrix each level works on:
%   m0 (level 1, kept for the small cases): m0_rows, m0_counts, m0_words = row numbers, entries per column and words of its columns
%   m1, m2, ... (later levels): in full. For n379 m1 goes to workDir, and m1_cols, m1_sample hold 64 evenly spaced columns of it.
global P213
here = fileparts(mfilename('fullpath'));
gvs = fullfile(gvDir, 'src');
D = struct('gv', gvDir, 'copy', copyDir, 'here', here, 'in', inDir, 'out', outDir, 'work', workDir, 'part', part, ...
    'script', fullfile(here, 'p213', 'script'), 'record', fullfile(here, 'p213', 'record'), ...
    'file', fullfile(outDir, ['p213n4_' part '.jsonl']));
for f = {outDir, fullfile(outDir, 'blobs'), workDir}
    if ~isfolder(f{1}), mkdir(f{1}); end
end
if isfile(D.file), delete(D.file); end
warning('off', 'backtrace');
addpath(copyDir);
addpath(fullfile(gvs, 'gui', 'helper'), fullfile(gvs, 'ext', 'GenLouvain2.0'), fullfile(gvs, 'ext', 'GenLouvain2.0', 'privat'));
kit = jsondecode(fileread(fullfile(inDir, 'p213_n4.json')));
runs = kit.runs(strcmp({kit.runs.part}, part));
if isempty(runs), error('p213:n4:part', 'unknown part %s', part); end
failed = 0;
for k = 1:numel(runs)
    c = kit.cases(strcmp({kit.cases.name}, runs(k).kit_case));
    if ~one_run(D, runs(k), c), failed = failed + 1; end
    P213 = [];
end
if failed, error('p213:n4:failed', '%d of %d runs of part %s ended with an error (see their records)', failed, numel(runs), part); end
end

function ok = one_run(D, r, c)
global P213
ok = true;
rec = struct('case', r.id, 'part', r.part, 'outputs', struct(), 'notes', struct());
X = readwords(fullfile(D.in, c.file));
if c.direct
    B = sparse(reshape(X, c.N, c.N));
    W = {};
else
    B = [];
    W = windows(X, c.N, c.T);
end
use_standin(D, r.standin);
rec.notes.standin = r.standin;
rec.notes.handler_which = cellfun(@(p) clean_path(p, D), which('group_handler', '-all'), 'UniformOutput', false);
rec.notes.genlouvain_which = cellfun(@(p) clean_path(p, D), which('genlouvain', '-all'), 'UniformOutput', false);
rec.notes.multislice_which = cellfun(@(p) clean_path(p, D), which('genlouvain_multislice', '-all'), 'UniformOutput', false);
P213 = struct('level', 0, 'keep_b', r.keep_b, 'plan', {{}}, 'm', [], 'passes', [], 'is_sparse', [], 'cols', {{}}, 'numbering', {{}});
if strcmp(r.standin, 'script'), P213.plan = {c.partition(:)}; end
S = [];
q = [];
txt = '';
rng(c.seed, 'twister');
t0 = tic;
try
    if c.direct
        txt = evalc('[S, q] = genlouvain(B);');
    else
        txt = evalc('S = genlouvain_multislice(W{:});');
    end
    after = rand(1, 4);
    timing(D, r.id, toc(t0));
    rec.outputs.labels = S;
    rec.outputs.after = after;
    rec.outputs.forced = double(contains(txt, 'Forced symmetric'));
    if c.direct, rec.outputs.q = q; end
    rec = add_levels(D, rec, r);
catch err
    ok = false;
    rec.error = struct('identifier', err.identifier, 'message', clean_path(err.message, D));
    if ~isempty(err.stack), rec.error.top = sprintf('%s:%d', err.stack(1).name, err.stack(1).line); end
end
emit(D, rec);
end

function rec = add_levels(D, rec, r)
% what the stand-in kept: one matrix and one numbering per level
global P213
rec.notes.level_nodes = P213.m;
rec.notes.level_passes = P213.passes;
rec.notes.level_sparse = P213.is_sparse;
for L = 1:P213.level
    rec.outputs.(sprintf('num%d', L)) = P213.numbering{L};
    if L == 1
        if r.keep_b
            [rec.outputs.m0_rows, rec.outputs.m0_counts, rec.outputs.m0_words] = unpack(P213.cols{1});
        end
    else
        J = [P213.cols{L}{:}];
        P213.cols{L} = {};
        name = sprintf('m%d', L - 1);
        if ~isequal(size(J), [P213.m(L) P213.m(L)])
            error('p213:n4:columns', '%s: %d x %d words kept for %d nodes', name, size(J, 1), size(J, 2), P213.m(L));
        end
        if r.sample_first && L == 2
            writewords(fullfile(D.work, [r.id '_' name '.bin']), full(J));
            at = unique(round(linspace(1, P213.m(L), 64)));
            rec.outputs.([name '_cols']) = at;
            rec.outputs.([name '_sample']) = J(:, at);
        else
            rec.outputs.(name) = J;
        end
    end
end
end

function [rows, counts, words] = unpack(cols)
% the entries of sparse columns, in the order MATLAB lists them
n = numel(cols);
rows = cell(1, n);
words = cell(1, n);
counts = zeros(1, n);
for k = 1:n
    [i, ~, v] = find(cols{k});
    rows{k} = i(:);
    words{k} = v(:);
    counts(k) = numel(i);
end
rows = vertcat(rows{:});
words = vertcat(words{:});
end

function use_standin(D, which_one)
% puts one stand-in in front on the path, or none; functions that looked group_handler up before are cleared
on_path = strsplit(path, pathsep);
for f = {D.script, D.record}
    if any(strcmp(on_path, f{1})), rmpath(f{1}); end
end
if ~strcmp(which_one, 'none'), addpath(D.(which_one)); end
clear('genlouvain', 'genlouvain_multislice', 'group_handler');
rehash;
end

function W = windows(X, N, T)
A = reshape(X, N, N, T);
W = cell(1, T);
for w = 1:T
    W{w} = A(:, :, w);
end
end

function p = clean_path(p, D)
% no folder of the runner in a record
p = strrep(p, D.gv, '<GV>');
p = strrep(p, D.copy, '<COPY>');
p = strrep(p, D.here, '<DRV>');
end

function timing(D, id, secs)
% seconds of the call and the peak memory of this MATLAB process so far, outside the compared outputs
kb = 'unknown';
tok = regexp(fileread('/proc/self/status'), 'VmHWM:\s*(\d+)\s*kB', 'tokens', 'once');
if ~isempty(tok), kb = tok{1}; end
fid = fopen(fullfile(D.out, 'timing.tsv'), 'a');
fprintf(fid, '%s\t%s\t%.3f\t%s\n', D.part, id, secs, kb);
fclose(fid);
end

function X = readwords(f)
fid = fopen(f, 'r', 'ieee-be');
if fid < 0, error('p213:n4:open', 'cannot open an input file'); end
X = fread(fid, Inf, 'double=>double');
fclose(fid);
end

function writewords(f, v)
fid = fopen(f, 'w', 'ieee-be');
if fid < 0, error('p213:n4:open', 'cannot write an output file'); end
fwrite(fid, v, 'double');
fclose(fid);
end

function emit(D, rec)
names = fieldnames(rec.outputs);
for k = 1:numel(names)
    rec.outputs.(names{k}) = enc(D, rec.outputs.(names{k}), sprintf('%s__%s.bin', rec.case, names{k}));
end
fid = fopen(D.file, 'a');
fprintf(fid, '%s\n', jsonencode(rec));
fclose(fid);
end

function s = enc(D, v, blob)
% size and words; more than 4,096 words go to a file
v = full(double(v));
if numel(v) > 4096
    writewords(fullfile(D.out, 'blobs', blob), v);
    s = struct('size', size(v), 'blob', blob);
elseif isempty(v)
    s = struct('size', size(v), 'hex', {{}});
else
    s = struct('size', size(v), 'hex', {cellstr(num2hex(v(:)))'});
end
end
