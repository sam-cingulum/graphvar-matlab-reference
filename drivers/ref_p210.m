function ref_p210(bctDir, gvDir, inDir, outDir, part)
% P2-10 battery (R2026b): GraphVar 2.03a's own job path, run in batch. Inputs: inDir/p210_in.json and .bin (tools/gen_p210.py).
% Writes outDir/p210_<part>.jsonl, one JSON record per line; arrays of more than 4,096 words go to outDir/blobs as big-endian binary64.
% The driver calls GraphVar's CalcVars (the job behind the GUI's Calculate button) with the arguments GraphVar_calc passes it, after
% replacing the three GUI calls it makes (multiWaitbar, questdlg, errordlg) by stubs that draw nothing and record every dialog. It
% contains no copy of GraphVar code. Same-name wrappers (drivers/p210/wrapG, wrapE) put the engine's seed into MATLAB's stream before each
% randomiser call and each drawing menu item (P2-05 section 5, DEVIATIONS 31) and log it; arm G runs GraphVar's own function, arm E the
% engine's function where the engine differs on purpose (DEVIATIONS 40, 41, 48, 50, 51). BCT 2019-03-03 is first on the path.
%   env     the menu as getFunctions gives it, which() of every function the job calls, path order
%   inj     the wrappers against direct calls after the same seed: outputs, after, nesting, empty input
%   S0, S1  every executable (item, list) as its own job, 2 subjects x 2 thresholds (S1: 2 random networks per network, normalised)
%   M0, M1  all binding items of both lists in one job (M1: random networks on, not normalised)
%   rnd     random networks: which types get them, small-worldness
%   rfor    random networks ticked for one type only
%   dyn     dynamic subjects (windows), a mixed static/dynamic job
%   neg     negative weights (no threshold), the three weight rules, the item that refuses them
%   err     errors and dialogs: undefined menu name, an error after a file was written, zero-mean normalisation, absent p-value field
%   names   file names (threshold order, num2str collision), a region mask, absolute and p-value thresholds
%   bigB, bigW, bigC10 ... bigC13   n = 268, one subject, one threshold, random off
%   doc     C5 and I10, documentation only
% P2-10b parts (workflow ref-p210b.yml, inputs tools/gen_p210b.py; the parts above are those of run 1, except that part exp is gone):
%   inj     as above, but the direct call is made at nesting depth 1 (one evaluation), so all comparisons are like with like
%   c9e     C9, the engine's function (arm E), as run 1 ran it: S0, S1 and n = 268 jobs with run 1's names
%   S1b     the S1 jobs again on set nz (n = 16, negative-mean matrices) with absolute weights, so the normalisation divides by nonzero means
%   S1bn    the weighted items that need negative weights, on set nz with the weights kept
%   exp2    num2str of a list of doubles (the number format the CSV export writes, P2-10 section 5.3)
gvs = fullfile(gvDir, 'src');
if ~isfolder(outDir), mkdir(outDir); end
if ~isfolder(fullfile(outDir, 'blobs')), mkdir(fullfile(outDir, 'blobs')); end
out = fullfile(outDir, ['p210_' part '.jsonl']);
if isfile(out), delete(out); end
warning('off', 'backtrace');
warning('off', 'MATLAB:dispatcher:nameConflict');
addpath(fullfile(gvs, 'gui', 'helper'), fullfile(gvs, 'calc'), fullfile(gvs, 'gui'), gvs);
addpath(bctDir);
addpath(fullfile(gvs, 'ext', 'BCT'), '-end');
if strcmp(part, 'doc'), addpath(fullfile(gvs, 'ext', 'GenLouvain2.0'), '-end'); end
here = fileparts(mfilename('fullpath'));
D = struct('stubs', fullfile(here, 'p210', 'stubs'), 'common', fullfile(here, 'p210', 'common'), ...
    'wrapG', fullfile(here, 'p210', 'wrapG'), 'wrapE', fullfile(here, 'p210', 'wrapE'));
q = jsondecode(fileread(fullfile(inDir, 'p210_in.json')));
X = readwords(fullfile(inDir, 'p210_in.bin'));
tmp = getenv('RUNNER_TEMP');
if isempty(tmp), tmp = outDir; end
ctx = struct('q', {q}, 'X', {X}, 'D', {D}, 'out', out, 'outDir', outDir, 'tmp', fullfile(tmp, ['p210work_' part]), 'bct', bctDir, 'gv', gvDir);
global P210 P210O workspacePath running %#ok<NUSED>
P210 = struct('J', q.J, 'kNet', 0, 'kMeas', 0, 'depth', 0, 'log', {{}}, 'dlg', {{}}, 'arm', '');
capture_originals(ctx);
addpath(D.common, D.stubs);
switch part
    case 'env', do_env(ctx);
    case 'inj', do_inj(ctx);
    case 'S0', do_S(ctx, 0);
    case 'S1', do_S(ctx, 1);
    case 'M0', do_M(ctx, 0);
    case 'M1', do_M(ctx, 1);
    case 'rnd', do_rnd(ctx);
    case 'rfor', do_rfor(ctx);
    case 'dyn', do_dyn(ctx);
    case 'neg', do_neg(ctx);
    case 'err', do_err(ctx);
    case 'names', do_names(ctx);
    case 'bigB', do_big(ctx, 'B', {});
    case 'bigW', do_big(ctx, 'W', {'C10', 'C11', 'C12', 'C13'});
    case 'bigC10', do_big(ctx, 'W', {'C10'}, true);
    case 'bigC11', do_big(ctx, 'W', {'C11'}, true);
    case 'bigC12', do_big(ctx, 'W', {'C12'}, true);
    case 'bigC13', do_big(ctx, 'W', {'C13'}, true);
    case 'doc', do_doc(ctx);
    case 'c9e', do_c9e(ctx);
    case 'S1b', do_S1b(ctx, 0);
    case 'S1bn', do_S1b(ctx, 1);
    case 'exp2', do_exp2(ctx);
    otherwise, error('ref_p210:part', 'unknown part %s', part);
end
if isfolder(ctx.tmp), rmdir(ctx.tmp, 's'); end
end

% ------------------------------------------------------------------------------------------------ setup
function X = readwords(f)
fid = fopen(f, 'r', 'ieee-be');
if fid < 0, error('ref_p210:open', 'cannot open %s', f); end
u = fread(fid, Inf, '*uint64');
fclose(fid);
X = typecast(u, 'double');
X = X(:);
end

function capture_originals(ctx)
% handles to the original functions, taken before any wrapper folder is on the path (a handle keeps the file it resolved to)
global P210O
names = {'randmio_und', 'modularity_louvain_und', 'modularity_louvain_QOut_und', 'modularity_louvain_und_sign', ...
    'modularity_louvain_QOut_und_sign', 'modularity_finetune_und_sign', 'modularity_finetune_QOut_und_sign', 'hneg_Louvain', ...
    'hpos_Louvain', 'hneg_Newman', 'hpos_Newman'};
P210O = struct();
for k = 1:numel(names)
    P210O.(names{k}) = str2func(names{k});
end
end

function set_arm(ctx, arm)
% G: wrapG on the path in front. E: wrapE in front of wrapG. The stubs and the common folder stay on the path.
global P210
for d = {ctx.D.wrapG, ctx.D.wrapE}
    if contains(path, d{1}), rmpath(d{1}); end
end
addpath(ctx.D.wrapG);
if strcmp(arm, 'E'), addpath(ctx.D.wrapE); end
rehash;
P210.arm = arm;
end

% ------------------------------------------------------------------------------------------------ one job
function s = defjob(name, setName, arm)
s = struct('name', name, 'set', setName, 'arm', arm, 'thr', [0.3 0.5], 'thrType', 1, 'B', {{}}, 'W', {{}}, 'doRandom', 0, 'nRandom', 0, ...
    'forType', [1 1], 'sw', 0, 'norm', 0, 'wAdj', 0, 'dynStr', 'Summary: Variance over time', 'mask', [], 'matrixName', 'R', ...
    'noP', 0, 'iter', 3);
end

function rec = run_job(ctx, s)
% builds the workspace and the subject files of one job, runs CalcVars as GraphVar_calc does, and records everything it left
global P210 workspacePath running
q = ctx.q;
rec = newrec(s.name, 'job');
emit(ctx.out, ctx.outDir, newrec([s.name '-begin'], 'begin'));
wd = fullfile(ctx.tmp, regexprep(s.name, '[^A-Za-z0-9_-]', '_'));
if isfolder(wd), rmdir(wd, 's'); end
gvdir = fullfile(wd, 'results', 'default', 'GraphVars');
mkdir(gvdir); mkdir(fullfile(wd, 'results', 'default', 'RandomizedShuffel')); mkdir(fullfile(wd, 'subjects'));
brainSheet = 'brain.csv'; variableSheet = 'vars.csv'; %#ok<NASGU>
save(fullfile(wd, 'Workspace.mat'), 'brainSheet', 'variableSheet');
[files, n] = make_subjects(ctx, s, wd);
set_arm(ctx, s.arm);
P210.J = q.J; P210.kNet = 0; P210.kMeas = 0; P210.depth = 0; P210.log = {}; P210.dlg = {};
workspacePath = wd;
running = 1;
fl = getFunctions(0);
[bn, ib] = pick(fl, q, 1, s.B);
[wn, iw] = pick(fl, q, 2, s.W);
rec.notes.items = [ib iw];
brain = ones(1, n);
if ~isempty(s.mask), brain(s.mask) = 0; end
nSub = numel(files);
tasks = folder('All Tasks', 1, 1, { ...
    folder('Create Shuffeld Subjects', 1, nSub), ...
    folder('Thresholds', 1, numel(s.thr), { ...
        folder('Types', 0, 2, { folder('Thresholding Subject', 1, nSub), folder('Randomize Subject', 1, nSub * s.nRandom) }), ...
        folder('Graph Function', 1, numel(bn) + numel(wn), { folder('Subject', 1, nSub + s.nRandom * nSub) }) ...
    }) }).init();
notes = struct('which_route', which('route_efficiency2'), 'which_c2', which('modularity_louvain_und'), ...
    'which_c7', which('modularity_louvain_QOut_und_sign'), 'which_hneg', which('hneg_Louvain'), 'which_rand', which('randmio_und'));
rec.notes.which = notes;
dfile = fullfile(wd, 'diary.txt');
diary(dfile); diary on;
lastwarn('');
rec.notes.res_set = 0;
t0 = tic;
try
    res = CalcVars(s.thr, s.thrType, brain, {bn, wn, {}, {}}, files, 'TaskPlaner', tasks, 'MatrixName', s.matrixName, 'FilePos', [1 4], ...
        'DoRandom', s.doRandom, 'nRandom', s.nRandom, 'RandomFunction', {'randmio_und'}, 'RandomIterations', s.iter, ...
        'Smallworldness', s.sw, 'randomForType', s.forType, 'pValueField', 'PValMatrix', 'TestAgainstRandom', 0, ...
        'DoShuffelRandom', 0, 'NShuffelRandom', 0, 'Normalize', s.norm, 'RandomRaw', {'random_shuffle'}, 'RandomRawIter', 0, ...
        'NoCorr', 1, 'InterimResult', 'default', 'weightAdjust_Thr', s.wAdj, 'DynamicGraphVar', {s.dynStr}, 'n_multislice', 1, 'n_alpha', 1);
    rec.outputs.res = double(res);
    rec.notes.res_set = 1;
catch err
    rec.error = errs(err);
end
rec.notes.seconds_x1000 = round(1000 * toc(t0));
diary off;
[wmsg, wid] = lastwarn;
rec.notes.lastwarn = struct('id', wid, 'msg', wmsg);
rec.notes.stdout = clip(fileread_safe(dfile), 6000);
rec.notes.dialogs = P210.dlg;
rec.notes.wraplog = fixlog(P210.log);
rec.notes.counts = [P210.kNet P210.kMeas];
rec.notes.files = collect(ctx, wd);
if isfile(fullfile(wd, 'results', 'default', 'Settings.mat'))
    S = load(fullfile(wd, 'results', 'default', 'Settings.mat'));
    rec.notes.settings = enc(ctx, S.loc, s.name, 'loc');
else
    rec.notes.settings = 'absent';
end
if isfolder(wd) && ~isfield(s, 'keep'), rmdir(wd, 's'); end
emit(ctx.out, ctx.outDir, rec);
end

function [files, n] = make_subjects(ctx, s, wd)
q = ctx.q;
sets = q.sets.(s.set);
n = sets.n;
subs = sets.subjects;
files = cell(1, numel(subs));
for k = 1:numel(subs)
    sb = subs(k);
    if sb.nwin == 0
        R = reshape(ctx.X(sb.off + (1:n*n)), n, n);
        P = 1 - abs(R);
        P(1:n+1:end) = 0;
        c = struct('R', R, 'PValMatrix', P);
        if s.noP, c = rmfield(c, 'PValMatrix'); end
    else
        R = cell(1, sb.nwin);
        P = cell(1, sb.nwin);
        for w = 1:sb.nwin
            M = reshape(ctx.X(sb.off + (w - 1) * n * n + (1:n*n)), n, n);
            R{w} = M;
            P{w} = 1 - abs(M);
        end
        c = struct('R', {R}, 'PValMatrix', {P}, 'is_dyn', 1);
    end
    files{k} = fullfile(wd, 'subjects', [sb.name '.mat']);
    save(files{k}, '-struct', 'c');
end
end

function [names, info] = pick(fl, q, L, ids)
% the job's function list for list L (1 binary, 2 weighted): GraphVar's list box returns the chosen entries in menu order
col = fl{L};
letter = 'BW';
its = q.items;
pos = zeros(1, numel(ids));
info = {};
for k = 1:numel(ids)
    j = find(strcmp({its.id}, ids{k}) & strcmp({its.list}, letter(L)), 1);
    it = its(j);
    i = find(strcmp(col(:, 2), it.fn), 1);
    if isempty(i), error('ref_p210:menu', 'no menu entry %s in list %s', it.fn, letter(L)); end
    pos(k) = i;
    info{end+1} = struct('id', ids{k}, 'list', letter(L), 'fn', it.fn, 'pos', i, 'label_ok', isequal(col{i, 1}, it.label), 'type', col{i, 3}); %#ok<AGROW>
end
pos = sort(pos);
names = col(pos, 2);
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
q = ctx.q;
rec = newrec('p210-env', 'env');
rec.notes.version = version;
rec.notes.lapack = version('-lapack');
rec.notes.blas = version('-blas');
rec.notes.J = q.J;
fl = getFunctions(0);
rec.notes.menu_sizes = [size(fl{1}, 1) size(fl{2}, 1)];
tab = {};
for k = 1:numel(q.items)
    it = q.items(k);
    L = 1 + strcmp(it.list, 'W');
    i = find(strcmp(fl{L}(:, 2), it.fn), 1);
    r = struct('id', it.id, 'list', it.list, 'fn', it.fn, 'found', double(~isempty(i)));
    if ~isempty(i)
        r.pos = i; r.type = fl{L}{i, 3}; r.label_ok = double(isequal(fl{L}{i, 1}, it.label)); r.label = fl{L}{i, 1};
    end
    r.exist = exist(it.fn);
    r.which = clean(which(it.fn), ctx);
    tab{end+1} = r; %#ok<AGROW>
end
rec.notes.items = tab;
nm = {'CalcVars', 'getFunctions', 'folder', 'getArgs', 'abs_rel_correct', 'GraphVarError', 'isParallel', 'multiWaitbar', 'questdlg', 'errordlg', ...
    'threshold_proportional', 'threshold_absolute', 'randmio_und', 'community_louvain', 'modularity_und', 'diversity_coef_sign', ...
    'consensus_und', 'agreement', 'modularity_cOut_und', 'modularity_louvain_cOut_und', 'rout_efficiency', 'rout_efficiency2', ...
    'rout_efficiency_Erout', 'rout_efficiency_Eloc', 'smallworldness_bu', 'smallworldness_wu', 'importSpreadsheet', 'dlmcell'};
w = struct();
for k = 1:numel(nm), w.(nm{k}) = clean(which(nm{k}), ctx); end
rec.notes.which = w;
try
    rec.notes.isParallel = isParallel;
catch err
    rec.notes.isParallel_error = errs(err);
end
emit(ctx.out, ctx.outDir, rec);
set_arm(ctx, 'E');
rec = newrec('p210-env-armE', 'env');
w = struct();
for k = {'route_efficiency2', 'route_efficiency_Erout', 'route_efficiency_Eloc', 'modularity_louvain_und', 'modularity_louvain_QOut_und_sign', ...
        'modularity_finetune_QOut_und_sign', 'hneg_Louvain', 'hpos_Louvain', 'randmio_und', 'modularity_louvain_und_sign', 'questdlg'}
    w.(k{1}) = clean(which(k{1}), ctx);
end
rec.notes.which = w;
emit(ctx.out, ctx.outDir, rec);
end

function do_inj(ctx)
% each wrapper (arm G) and each engine function (arm E) against a direct call after the same seed
global P210 P210O
q = ctx.q;
W0 = threshold_proportional(reshape(ctx.X(q.sets.small.subjects(1).off + (1:144)), 12, 12), 0.5);
Wb = double(W0 ~= 0);
cases = {};
% name, arm, kind, direct function, input
G = {'modularity_louvain_und', 'modularity_louvain_QOut_und', 'modularity_louvain_und_sign', 'modularity_louvain_QOut_und_sign', ...
    'modularity_finetune_und_sign', 'modularity_finetune_QOut_und_sign', 'hneg_Newman', 'hpos_Newman', 'hneg_Louvain', 'hpos_Louvain'};
for k = 1:numel(G)
    cases(end+1, :) = {G{k}, 'G', 'meas', P210O.(G{k}), W0}; %#ok<AGROW>
end
cases(end+1, :) = {'randmio_und', 'G', 'net', @(W) P210O.randmio_und(W, 3), Wb};
cases(end+1, :) = {'modularity_louvain_und', 'E', 'meas', @p210_core_c2, W0};
cases(end+1, :) = {'modularity_louvain_QOut_und_sign', 'E', 'meas', @p210_core_c7, W0};
cases(end+1, :) = {'modularity_finetune_QOut_und_sign', 'E', 'meas', @p210_core_c9, W0};
cases(end+1, :) = {'hneg_Louvain', 'E', 'meas', @p210_core_c10, W0};
cases(end+1, :) = {'hpos_Louvain', 'E', 'meas', @p210_core_c11, W0};
for k = 1:size(cases, 1)
    [nm, arm, kind, fh, W] = cases{k, :};
    rec = newrec(sprintf('p210-inj-%s-%s', arm, nm), 'inj');
    set_arm(ctx, arm);
    P210.kNet = 4; P210.kMeas = 6; P210.depth = 0; P210.log = {}; P210.dlg = {};
    try
        if strcmp(kind, 'net'), seed = mod(P210.J + 4, 2^32); else, seed = mod(P210.J + 2^31 + 6, 2^32); end
        if strcmp(kind, 'net'), o1 = feval(nm, W, 3); else, o1 = feval(nm, W); end
        lg = P210.log;
        rec.notes.nlog = numel(lg);
        e = lg{1};
        rec.notes.seed_logged = e.seed; rec.notes.seed_expected = seed; rec.notes.k_logged = e.k;
        rng(seed, 'twister');
        P210.depth = 1;     % P2-10b: the direct call is ONE evaluation, as inside a wrapped call (depth above 0 passes inner calls through);
        o2 = fh(W);         % at depth 0 the inner wrapped calls of a nesting item would reseed each of their own runs
        P210.depth = 0;
        a2 = rand(1, 4);
        rec.outputs.wrapped = o1;
        rec.outputs.direct = o2;
        rec.outputs.after_logged = e.after;
        rec.outputs.after_direct = a2;
        rec.notes.out_equal = double(isequal(typecast(double(o1(:)), 'uint64'), typecast(double(o2(:)), 'uint64')));
        rec.notes.after_equal = double(isequal(typecast(e.after, 'uint64'), typecast(a2, 'uint64')));
        rec.notes.counts_after = [P210.kNet P210.kMeas];
        rec.notes.which = clean(which(nm), ctx);
        rec.notes.wrapper_handle_file = clean(func2str_file(fh), ctx);
    catch err
        P210.depth = 0;
        rec.error = errs(err);
        rec.notes.log_after_error = fixlog(P210.log);
        try
            rng(seed, 'twister');
            P210.depth = 1;
            fh(W);
            P210.depth = 0;
        catch err2
            P210.depth = 0;
            rec.notes.direct_error = errs(err2);
        end
    end
    emit(ctx.out, ctx.outDir, rec);
end
% an empty input passes through unseeded and uncounted; a nested call is not a second evaluation
set_arm(ctx, 'G');
P210.kNet = 0; P210.kMeas = 0; P210.depth = 0; P210.log = {};
rec = newrec('p210-inj-empty', 'inj');
try
    rng(7, 'twister'); s0 = rng;
    r = modularity_louvain_und_sign(zeros(0, 0)); %#ok<NASGU>
    s1 = rng;
    rec.notes.empty_state_same = double(isequal(s0, s1));
    rec.notes.empty_counts = [P210.kNet P210.kMeas];
    rec.notes.empty_log = fixlog(P210.log);
catch err
    rec.error = errs(err);
    rec.notes.empty_log = fixlog(P210.log);
end
emit(ctx.out, ctx.outDir, rec);
P210.kNet = 0; P210.kMeas = 0; P210.log = {};
rec = newrec('p210-inj-nested', 'inj');
try
    r = modularity_louvain_QOut_und_sign(W0); %#ok<NASGU>
    rec.notes.nested_counts = [P210.kNet P210.kMeas];
    rec.notes.nested_log = fixlog(P210.log);
catch err
    rec.error = errs(err);
    rec.notes.nested_log = fixlog(P210.log);
end
emit(ctx.out, ctx.outDir, rec);
end

function do_S(ctx, withRandom)
q = ctx.q;
for k = 1:numel(q.items)
    it = q.items(k);
    if it.doc, continue, end
    arms = {'G'};
    if strcmp(it.arm, 'E'), arms = {'E', 'G'}; end
    for a = arms
        s = defjob(sprintf('S%d-%s-%s-%s', withRandom, it.list, it.id, a{1}), 'small', a{1});
        if strcmp(it.list, 'B'), s.B = {it.id}; else, s.W = {it.id}; end
        if withRandom, s.doRandom = 1; s.nRandom = q.refs.nRandom; s.norm = 1; s.iter = q.refs.randomIter; end
        run_job(ctx, s);
    end
end
end

function do_M(ctx, withRandom)
q = ctx.q;
s = defjob(sprintf('M%d-all', withRandom), 'small', 'E');
for k = 1:numel(q.items)
    it = q.items(k);
    if it.doc, continue, end
    if strcmp(it.list, 'B'), s.B{end+1} = it.id; else, s.W{end+1} = it.id; end
end
if withRandom, s.doRandom = 1; s.nRandom = q.refs.nRandom; s.iter = q.refs.randomIter; end
run_job(ctx, s);
end

function do_rnd(ctx)
q = ctx.q;
nR = q.refs.nRandom; it = q.refs.randomIter;
% r1: random networks ticked for both types, items in the binary list only
s = defjob('rnd1-both-types-binary-items', 'small', 'G'); s.B = {'C1'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; run_job(ctx, s);
% r2: both lists
s = defjob('rnd2-both-lists', 'small', 'G'); s.B = {'C1'}; s.W = {'C1'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; run_job(ctx, s);
% r3: and small-worldness
s = defjob('rnd3-smallworld', 'small', 'G'); s.B = {'C1'}; s.W = {'C1'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; s.sw = 1; run_job(ctx, s);
% r4: small-worldness with items in the binary list only
s = defjob('rnd4-smallworld-binary-items', 'small', 'G'); s.B = {'C1'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; s.sw = 1; run_job(ctx, s);
% r5: one random network, a drawing item (the stream order of items and networks)
s = defjob('rnd5-one-random-drawing', 'small', 'E'); s.B = {'C4'}; s.W = {'C4', 'C6'}; s.doRandom = 1; s.nRandom = 1; s.iter = it; run_job(ctx, s);
% r6: normalised, two lists, two drawing items
s = defjob('rnd6-normalised', 'small', 'E'); s.B = {'C2', 'C16'}; s.W = {'C2', 'C6'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; s.norm = 1; run_job(ctx, s);
end

function do_rfor(ctx)
q = ctx.q;
nR = q.refs.nRandom; it = q.refs.randomIter;
for ft = {[1 0], [0 1]}
    s = defjob(sprintf('rfor-%d%d', ft{1}), 'small', 'G'); s.B = {'C1', 'C4'}; s.W = {'C1', 'C4'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; s.forType = ft{1};
    run_job(ctx, s);
    s = defjob(sprintf('rfor-%d%d-norm', ft{1}), 'small', 'G'); s.B = {'C1'}; s.W = {'C1'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; s.forType = ft{1}; s.norm = 1;
    run_job(ctx, s);
    s = defjob(sprintf('rfor-%d%d-sw', ft{1}), 'small', 'G'); s.B = {'C1'}; s.W = {'C1'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; s.forType = ft{1}; s.sw = 1;
    run_job(ctx, s);
end
end

function do_dyn(ctx)
q = ctx.q;
nR = q.refs.nRandom; it = q.refs.randomIter;
s = defjob('dyn1-var', 'dyn', 'G'); s.B = {'C1', 'C3', 'C4'}; s.W = {'C1', 'C6'}; run_job(ctx, s);
s = defjob('dyn2-std', 'dyn', 'G'); s.B = {'C1', 'C3'}; s.W = {'C1'}; s.dynStr = 'Summary: Standard Deviation'; run_job(ctx, s);
s = defjob('dyn3-var-random', 'dyn', 'G'); s.B = {'C1', 'C4'}; s.W = {'C1'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; run_job(ctx, s);
s = defjob('dyn4-var-random-norm', 'dyn', 'G'); s.B = {'C1'}; s.W = {'C1'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; s.norm = 1; run_job(ctx, s);
s = defjob('dyn5-select-dynamic', 'dyn', 'G'); s.B = {'C1'}; s.dynStr = 'Select Dynamic'; run_job(ctx, s);
s = defjob('dyn6-smallworld', 'dyn', 'G'); s.B = {'C1'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; s.sw = 1; run_job(ctx, s);
s = defjob('dyn7-mixed-static-dynamic', 'mixed', 'G'); s.B = {'C1', 'C3'}; run_job(ctx, s);
s = defjob('dyn8-mixed-static-dynamic-weighted', 'mixed', 'G'); s.W = {'C1'}; run_job(ctx, s);
end

function do_neg(ctx)
% no threshold (type 4, the GUI passes [0 0]): negative weights are kept, the diagonal is cleared
s = defjob('neg1-keep', 'small', 'E'); s.thrType = 4; s.thr = [0 0]; s.B = {'C1', 'C16'}; s.W = {'C6', 'C8', 'C14', 'C15', 'C16', 'C1'}; run_job(ctx, s);
s = defjob('neg2-community-louvain-refuses', 'small', 'G'); s.thrType = 4; s.thr = [0 0]; s.W = {'C1', 'C4'}; run_job(ctx, s);
s = defjob('neg3-abs', 'small', 'E'); s.thrType = 4; s.thr = [0 0]; s.W = {'C6', 'C4'}; s.wAdj = 1; run_job(ctx, s);
s = defjob('neg4-negtozero', 'small', 'E'); s.thrType = 4; s.thr = [0 0]; s.W = {'C6', 'C4'}; s.wAdj = 2; run_job(ctx, s);
end

function do_err(ctx)
q = ctx.q;
nR = q.refs.nRandom; it = q.refs.randomIter;
s = defjob('err1-undefined-menu-name', 'small', 'G'); s.B = {'C1', 'I7', 'I1'}; run_job(ctx, s);
s = defjob('err2-error-after-first-file', 'small', 'G'); s.thrType = 4; s.thr = [0 0]; s.W = {'C1', 'C4', 'C3'}; run_job(ctx, s);
s = defjob('err3-zero-mean', 'small', 'G'); s.thrType = 2; s.thr = [2 3]; s.B = {'C1', 'C16'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; s.norm = 1; run_job(ctx, s);
s = defjob('err4-no-pvalue-field', 'small', 'G'); s.thrType = 3; s.thr = [0.5 0.7]; s.B = {'C1'}; s.noP = 1; run_job(ctx, s);
s = defjob('err5-absent-matrix-field', 'small', 'G'); s.B = {'C1'}; s.matrixName = 'X'; run_job(ctx, s);
s = defjob('err6-error-in-second-subject-window', 'mixed', 'G'); s.B = {'C1'}; s.dynStr = 'Select Dynamic'; run_job(ctx, s);
end

function do_names(ctx)
q = ctx.q;
nR = q.refs.nRandom; it = q.refs.randomIter;
s = defjob('names1-collide', 'small', 'G'); s.thr = q.refs.collide'; s.B = {'C1', 'C3'}; s.doRandom = 1; s.nRandom = nR; s.iter = it; run_job(ctx, s);
s = defjob('names2-order', 'small', 'G'); s.thr = [0.5 0.3]; s.B = {'C1'}; s.W = {'C1'}; run_job(ctx, s);
s = defjob('names3-region-mask', 'small', 'G'); s.mask = [3 8]; s.B = {'C1', 'C16'}; s.W = {'C1'}; run_job(ctx, s);
s = defjob('names4-absolute', 'small', 'G'); s.thrType = 2; s.thr = [0.2 0.4]; s.B = {'C1'}; s.W = {'C1'}; run_job(ctx, s);
s = defjob('names5-pvalue', 'small', 'G'); s.thrType = 3; s.thr = [0.5 0.7]; s.B = {'C1'}; s.W = {'C1'}; run_job(ctx, s);
s = defjob('names6-no-threshold-duplicate', 'small', 'G'); s.thrType = 4; s.thr = [0 0]; s.B = {'C1'}; s.W = {'C1'}; run_job(ctx, s);
s = defjob('names7-rand-files', 'small', 'G'); s.B = {'C1'}; s.doRandom = 1; s.nRandom = 3; s.iter = it; s.thr = 0.3; run_job(ctx, s);
end

function do_big(ctx, listName, skip, only)
q = ctx.q;
if nargin < 4, only = false; end
for k = 1:numel(q.items)
    it = q.items(k);
    if it.doc || ~strcmp(it.list, listName), continue, end
    inSkip = any(strcmp(skip, it.id));
    if only && ~inSkip, continue, end
    if ~only && inSkip, continue, end
    s = defjob(sprintf('big-%s-%s-%s', it.list, it.id, it.arm), 'big', it.arm);
    s.thr = 0.3;
    if strcmp(it.list, 'B'), s.B = {it.id}; else, s.W = {it.id}; end
    run_job(ctx, s);
end
end

function do_doc(ctx)
q = ctx.q;
s = defjob('doc-C5-W', 'small', 'G'); s.W = {'C5'}; run_job(ctx, s);
s = defjob('doc-I10-B', 'small', 'G'); s.B = {'I10'}; run_job(ctx, s);
s = defjob('doc-I10-W', 'small', 'G'); s.W = {'I10'}; run_job(ctx, s);
s = defjob('doc-C5-W-random', 'small', 'G'); s.W = {'C5'}; s.doRandom = 1; s.nRandom = q.refs.nRandom; s.iter = q.refs.randomIter; run_job(ctx, s);
end

% ------------------------------------------------------------------------------------------------ P2-10b parts
function do_c9e(ctx)
% C9 with the rewritten engine function (drivers/p210/common/p210_core_c9.m): the three jobs of run 1 that held C9 arm E alone, same names
q = ctx.q;
s = defjob('S0-W-C9-E', 'small', 'E'); s.W = {'C9'};
run_job(ctx, s);
s = defjob('S1-W-C9-E', 'small', 'E'); s.W = {'C9'}; s.doRandom = 1; s.nRandom = q.refs.nRandom; s.norm = 1; s.iter = q.refs.randomIter;
run_job(ctx, s);
s = defjob('big-W-C9-E', 'big', 'E'); s.thr = 0.3; s.W = {'C9'};
run_job(ctx, s);
end

function do_S1b(ctx, negKept)
% S1 again on set nz (P2-10b): random networks on, normalised. negKept = 0: every executable pair, weights made absolute (weight rule 1), so
% the random networks' means are nonzero wherever the item can be nonzero. negKept = 1: the weighted items that are zero without negative
% weights (C10, C12, C15), weights kept (rule 0). Settings in q.refs.s1b (tools/gen_p210b.py).
q = ctx.q;
r = q.refs.s1b;
for k = 1:numel(q.items)
    it = q.items(k);
    if it.doc, continue, end
    if negKept && not(strcmp(it.list, 'W') && any(strcmp(r.negItems, it.id))), continue, end
    arms = {'G'};
    if strcmp(it.arm, 'E'), arms = {'E', 'G'}; end
    for a = arms
        if negKept, tag = 'S1bn'; else, tag = 'S1b'; end
        s = defjob(sprintf('%s-%s-%s-%s', tag, it.list, it.id, a{1}), 'nz', a{1});
        s.thr = r.thr(:)';
        if strcmp(it.list, 'B'), s.B = {it.id}; else, s.W = {it.id}; end
        s.doRandom = 1; s.nRandom = r.nRandom; s.norm = 1; s.iter = q.refs.randomIter;
        if negKept, s.wAdj = 0; else, s.wAdj = r.wAdj; end
        run_job(ctx, s);
    end
end
end

function do_exp2(ctx)
% num2str of each double in q.fmt (the numbers the CSV export writes are num2str of a stored double, P2-10 section 5.3). One record: the
% input words and the text of each (every character is ASCII, so the JSON text is the byte string).
q = ctx.q;
x = ctx.X(q.fmt.off + (1:q.fmt.count));
rec = newrec('p210b-exp2', 'exp2');
t = cell(1, numel(x));
for k = 1:numel(x)
    t{k} = num2str(x(k));
end
rec.notes.words = cellstr(num2hex(x))';
rec.notes.texts = t;
rec.notes.lens = cellfun(@numel, t);
rec.notes.classes = unique(cellfun(@class, t, 'UniformOutput', false));
emit(ctx.out, ctx.outDir, rec);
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

function t = fileread_safe(f)
if isfile(f), t = fileread(f); else, t = ''; end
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

function lg = fixlog(L)
lg = {};
for k = 1:numel(L)
    e = L{k};
    if ~isempty(e.after), e.after = cellstr(num2hex(e.after))'; end
    lg{end+1} = e; %#ok<AGROW>
end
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
