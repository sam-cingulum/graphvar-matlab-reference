function ref_negzero(bctDir, gvDir, inDir, outDir, part)
% Negative-zero battery (R2026b). Question: where does GraphVar 2.03a's job path set, keep or flip the sign of a zero between the loaded
% connectivity matrix and the matrix a measure receives, and in which output words does that show. Inputs: inDir/negzero_in.json and .bin
% (tools/gen_negzero.py). Writes outDir/negzero_<part>.jsonl, one JSON record per line; arrays of more than 4,096 words go to outDir/blobs.
% The driver calls GraphVar's CalcVars (the job behind the GUI's Calculate button) with the arguments GraphVar_calc passes it, after replacing
% the three GUI calls it makes (multiWaitbar, questdlg, errordlg) by stubs that draw nothing and record every dialog (as ref_p210.m does).
% Same-name recording wrappers (drivers/negzero/wrap) log the matrix a menu item receives, every word, and call the original; they compute
% nothing. The driver contains no copy of GraphVar or BCT code. BCT 2019-03-03 is first on the path, then GraphVar's folders, then
% GraphVar's bundled BCT (the order of P2-10).
%   env    version, which() of every function the job calls, the menu rows of the items used
%   con    construction: threshold type 1 to 4 x weight rule 0, 1, 2 on subjects A (symmetric), B (asymmetric), C (positive, sparse); the log of
%          the matrices the binary item and the weighted item received (original subjects)
%   mask   the same with a region mask (regions 5 and 9 removed), all four threshold types
%   dyn    a dynamic subject (two windows), absolute threshold
%   out    output words: strengths (GraphVar's strength items) on A and B; route efficiency items (I7, I8, I9) on C, D, E and F
%   rnd    random networks, one randomiser per job (nine randomisers); the log has the original and the random matrices each item received
%   nrm    normalisation by the mean over random networks, with and without a node whose row and column are all -0
%   rdir   the nine randomisers called directly on crafted inputs: the input words and the output words, after each the next four rand values
gvs = fullfile(gvDir, 'src');
if ~isfolder(outDir), mkdir(outDir); end
if ~isfolder(fullfile(outDir, 'blobs')), mkdir(fullfile(outDir, 'blobs')); end
out = fullfile(outDir, ['negzero_' part '.jsonl']);
if isfile(out), delete(out); end
warning('off', 'backtrace');
warning('off', 'MATLAB:dispatcher:nameConflict');
addpath(fullfile(gvs, 'gui', 'helper'), fullfile(gvs, 'calc'), fullfile(gvs, 'gui'), gvs);
addpath(bctDir);
addpath(fullfile(gvs, 'ext', 'BCT'), '-end');
here = fileparts(mfilename('fullpath'));
D = struct('stubs', fullfile(here, 'negzero', 'stubs'), 'common', fullfile(here, 'negzero', 'common'), 'wrap', fullfile(here, 'negzero', 'wrap'));
q = jsondecode(fileread(fullfile(inDir, 'negzero_in.json')));
X = readwords(fullfile(inDir, 'negzero_in.bin'));
tmp = getenv('RUNNER_TEMP');
if isempty(tmp), tmp = outDir; end
ctx = struct('q', {q}, 'X', {X}, 'D', {D}, 'out', out, 'outDir', outDir, 'tmp', fullfile(tmp, ['nzwork_' part]), 'bct', bctDir, 'gv', gvDir);
global NZ workspacePath running %#ok<NUSED>
NZ = struct('log', {{}}, 'dlg', {{}}, 'calls', 0, 'orig', struct());
NZ.orig.degrees_und = str2func('degrees_und');   % taken before the wrapper folder is on the path, as ref_p210.m does
addpath(D.common, D.stubs, D.wrap);
rehash;
switch part
    case 'env', do_env(ctx);
    case {'con', 'mask', 'dyn', 'out', 'rnd', 'nrm'}, do_jobs(ctx, part);
    case 'rdir', do_rdir(ctx);
    otherwise, error('ref_negzero:part', 'unknown part %s', part);
end
if isfolder(ctx.tmp), rmdir(ctx.tmp, 's'); end
end

% ------------------------------------------------------------------------------------------------ setup
function X = readwords(f)
fid = fopen(f, 'r', 'ieee-be');
if fid < 0, error('ref_negzero:open', 'cannot open %s', f); end
u = fread(fid, Inf, '*uint64');
fclose(fid);
X = typecast(u, 'double');
X = X(:);
end

function M = getmat(ctx, name)
n = ctx.q.n;
M = reshape(ctx.X(ctx.q.mats.(name).off + (1:n*n)), n, n);
end

function names = pick(fl, L, fns)
% the job's function list for list L (1 binary, 2 weighted): GraphVar's list box returns the chosen entries in menu order
col = fl{L};
pos = zeros(1, numel(fns));
for k = 1:numel(fns)
    i = find(strcmp(col(:, 2), fns{k}), 1);
    if isempty(i), error('ref_negzero:menu', 'no menu entry %s in list %d', fns{k}, L); end
    pos(k) = i;
end
pos = sort(pos);
names = col(pos, 2);
end

function c = tocell(v)
if isempty(v)
    c = {};
elseif iscell(v)
    c = v(:)';
else
    c = {v};
end
end

% ------------------------------------------------------------------------------------------------ jobs
function do_jobs(ctx, part)
q = ctx.q;
for k = 1:numel(q.jobs)
    jb = q.jobs(k);
    if strcmp(jb.part, part), run_job(ctx, jb); end
end
end

function [files, n] = make_subjects(ctx, jb, wd)
n = ctx.q.n;
subs = jb.subjects;
files = cell(1, numel(subs));
for k = 1:numel(subs)
    if iscell(subs), sb = subs{k}; else, sb = subs(k); end
    if isfield(sb, 'win')
        wins = tocell(sb.win);
        ps = tocell(sb.P);
        R = cell(1, numel(wins));
        P = cell(1, numel(wins));
        for w = 1:numel(wins)
            R{w} = getmat(ctx, wins{w});
            P{w} = getmat(ctx, ps{w});
        end
        c = struct('R', {R}, 'PValMatrix', {P}, 'is_dyn', 1);
    else
        c = struct('R', getmat(ctx, sb.R), 'PValMatrix', getmat(ctx, sb.P));
    end
    files{k} = fullfile(wd, 'subjects', [sb.name '.mat']);
    save(files{k}, '-struct', 'c');
end
end

function rec = run_job(ctx, jb)
% builds the workspace and the subject files of one job, runs CalcVars as GraphVar_calc does, and records everything it left
global NZ workspacePath running
n = ctx.q.n;
rec = newrec(jb.name, jb.part);
emit(ctx.out, ctx.outDir, newrec([jb.name '-begin'], 'begin'));
wd = fullfile(ctx.tmp, regexprep(jb.name, '[^A-Za-z0-9_-]', '_'));
if isfolder(wd), rmdir(wd, 's'); end
mkdir(fullfile(wd, 'results', 'default', 'GraphVars')); mkdir(fullfile(wd, 'results', 'default', 'RandomizedShuffel')); mkdir(fullfile(wd, 'subjects'));
brainSheet = 'brain.csv'; variableSheet = 'vars.csv'; %#ok<NASGU>
save(fullfile(wd, 'Workspace.mat'), 'brainSheet', 'variableSheet');
files = make_subjects(ctx, jb, wd);
NZ.log = {}; NZ.dlg = {}; NZ.calls = 0;
workspacePath = wd;
running = 1;
fl = getFunctions(0);
bn = pick(fl, 1, tocell(jb.B));
wn = pick(fl, 2, tocell(jb.W));
thr = double(jb.thr(:))';
brain = ones(1, n);
if ~isempty(jb.mask), brain(double(jb.mask(:))) = 0; end
forType = double(jb.forType(:))';
nSub = numel(files);
nRandom = jb.nRandom;
tasks = folder('All Tasks', 1, 1, { ...
    folder('Create Shuffeld Subjects', 1, nSub), ...
    folder('Thresholds', 1, numel(thr), { ...
        folder('Types', 0, 2, { folder('Thresholding Subject', 1, nSub), folder('Randomize Subject', 1, nSub * nRandom) }), ...
        folder('Graph Function', 1, numel(bn) + numel(wn), { folder('Subject', 1, nSub + nRandom * nSub) }) ...
    }) }).init();
lastwarn('');
rec.notes.res_set = 0;
rec.notes.B = bn';
rec.notes.W = wn';
rng(jb.seed, 'twister');      % the stream CalcVars's randomiser draws from; GraphVar never seeds
try
    res = CalcVars(thr, jb.thrType, brain, {bn, wn, {}, {}}, files, 'TaskPlaner', tasks, 'MatrixName', 'R', 'FilePos', [1 4], ...
        'DoRandom', jb.doRandom, 'nRandom', nRandom, 'RandomFunction', {jb.randFn}, 'RandomIterations', jb.iter, ...
        'Smallworldness', 0, 'randomForType', forType, 'pValueField', 'PValMatrix', 'TestAgainstRandom', 0, ...
        'DoShuffelRandom', 0, 'NShuffelRandom', 0, 'Normalize', jb.norm, 'RandomRaw', {'random_shuffle'}, 'RandomRawIter', 0, ...
        'NoCorr', 1, 'InterimResult', 'default', 'weightAdjust_Thr', jb.wAdj, 'DynamicGraphVar', {jb.dynStr}, 'n_multislice', 1, 'n_alpha', 1);
    rec.outputs.res = double(res);
    rec.notes.res_set = 1;
catch err
    rec.error = errs(err);
end
rec.outputs.after = rand(1, 4);
[wmsg, wid] = lastwarn;
rec.notes.lastwarn = struct('id', wid, 'msg', wmsg);
rec.notes.dialogs = NZ.dlg;
rec.notes.wraplog = NZ.log;
rec.notes.calls = NZ.calls;
rec.notes.files = collect(ctx, wd);
if isfolder(wd), rmdir(wd, 's'); end
emit(ctx.out, ctx.outDir, rec);
end

function f = collect(ctx, wd)
% every file the job left under GraphVars: name, then every variable: class, size, words (cells element by element)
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
            e.(['v_' fn{j}]) = enc(ctx, S.(fn{j}), d(k).name, fn{j});
        end
    catch err
        e.error = errs(err);
    end
    f{end+1} = e; %#ok<AGROW>
end
end

% ------------------------------------------------------------------------------------------------ parts
function do_env(ctx)
global NZ
rec = newrec('negzero-env', 'env');
rec.notes.version = version;
rec.notes.lapack = version('-lapack');
rec.notes.blas = version('-blas');
nm = {'CalcVars', 'getFunctions', 'folder', 'getArgs', 'GraphVarError', 'isParallel', 'multiWaitbar', 'questdlg', 'errordlg', ...
    'threshold_proportional', 'threshold_absolute', 'randmio_und', 'randmio_und_connected', 'randmio_und_signed', 'randomizer_bin_und', ...
    'randmio_dir', 'randmio_dir_connected', 'randmio_dir_signed', 'null_model_und_sign', 'null_model_dir_sign', 'degrees_und', ...
    'strengths_dir', 'strengths_und_sign', 'strengths_und_sign_Spos', 'strengths_und_sign_Sneg', 'strengths_und_sign_vpos', ...
    'strengths_und_sign_vneg', 'route_efficiency2', 'route_efficiency_Erout', 'route_efficiency_Eloc', 'rout_efficiency2', ...
    'rout_efficiency_Erout', 'rout_efficiency_Eloc', 'rout_efficiency', 'distance_wei_floyd'};
w = struct();
for k = 1:numel(nm), w.(nm{k}) = clean(which(nm{k}), ctx); end
rec.notes.which = w;
rec.notes.orig_degrees_und = clean(func2str_file(NZ.orig.degrees_und), ctx);
fl = getFunctions(0);
tab = {};
bw = 'BW';
for L = 1:2
    names = {'degrees_und', 'route_efficiency2', 'route_efficiency_Erout', 'route_efficiency_Eloc', 'strengths_dir', 'strengths_und_sign_Spos', ...
        'strengths_und_sign_Sneg', 'strengths_und_sign_vpos', 'strengths_und_sign_vneg'};
    for k = 1:numel(names)
        i = find(strcmp(fl{L}(:, 2), names{k}), 1);
        r = struct('list', bw(L), 'fn', names{k}, 'found', double(~isempty(i)));
        if ~isempty(i), r.pos = i; r.label = fl{L}{i, 1}; end
        tab{end+1} = r; %#ok<AGROW>
    end
end
rec.notes.menu = tab;
rec.notes.menu_sizes = [size(fl{1}, 1) size(fl{2}, 1)];
emit(ctx.out, ctx.outDir, rec);
end

function do_rdir(ctx)
q = ctx.q;
for k = 1:numel(q.rdir)
    c = q.rdir(k);
    W = getmat(ctx, c.mat);
    rec = newrec(sprintf('rdir-%02d-%s-%s', k, c.name, c.mat), 'rdir');
    rec.notes.name = c.name; rec.notes.mat = c.mat; rec.notes.arg = c.arg; rec.notes.seed = c.seed;
    rec.outputs.input = W;
    rng(c.seed, 'twister');
    try
        f = str2func(c.name);
        R = f(W, c.arg);
        rec.outputs.R = R;
    catch err
        rec.error = errs(err);
    end
    rec.outputs.after = rand(1, 4);
    emit(ctx.out, ctx.outDir, rec);
end
end

% ------------------------------------------------------------------------------------------------ records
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

function p = clean(p, ctx)
p = strrep(p, ctx.bct, '<BCT>');
p = strrep(p, ctx.gv, '<GV>');
p = strrep(p, fileparts(mfilename('fullpath')), '<DRV>');
end

function f = func2str_file(fh)
i = functions(fh);
if isfield(i, 'file'), f = i.file; else, f = func2str(fh); end
end

function rec = newrec(caseId, part)
rec = struct('case', caseId, 'part', part, 'outputs', struct(), 'notes', struct());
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
    name = sprintf('%s__%s.bin', regexprep(caseId, '[^A-Za-z0-9_-]', '_'), fld);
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

function s = enc(ctx, v, caseId, fld)
% a stored variable: class, size and words; a cell element by element in column-major order
s = struct('class', class(v), 'size', size(v));
if iscell(v)
    c = cell(1, numel(v));
    for k = 1:numel(v)
        c{k} = enc(ctx, v{k}, caseId, sprintf('%s_%d', fld, k));
    end
    s.cells = c;
elseif isnumeric(v) || islogical(v)
    s.words = enc_plain(v, ctx.outDir, caseId, fld);
elseif ischar(v)
    s.text = v;
else
    s.other = 1;
end
end
