function ref_p208_r4(bctDir, gvDir, inDir, outDir, part, logDir)
% P2-08 RUN 4 battery (R2026b; design lead-inbox/P208-RUN4-DESIGN-2026-12-21.md, rulings R22 to R42). A copy of drivers/ref_p208.m (harness
% 14ae996, which stays byte-identical) with these changes only: the kit is inDir/p208_r4_in.json and .bin (tools/gen_p208_r4.py) for every
% part; the parts are env4 np4 npe4 sel4 hz4; collect_dir records the raw bytes of every saved file whose name does not end in .mat; do_env4
% dumps the window file's controls by two routes; in an arm-E two-group (GC2) job, run_chain calls p208_select (drivers/p208r4/common, the
% clean-room file of @nim-spec-p208-15, spec P2-08 v0.4.3 section 9.1 and DEVIATIONS 74 and 76) before the group job, writes the refusal
% record on GV:group:moreThanTwoLabels, puts drivers/p208r4/wrapsel in front (each helper call's C is stored) and records the engine's file
% positions as out:idx1 and out:idx2, which the permutation core also takes. Arm E uses drivers/p208r4/wrapE. The hook selects and stores;
% it computes nothing (design section 6.2). Everything below this paragraph is the run-3 driver's text unless the change list names it.
% Run-3 header follows.
% P2-08 battery (R2026b): GraphVar 2.03a's group community structure, run headless. Inputs: inDir/p208_in.json and .bin (tools/gen_p208.py).
% Writes outDir/p208_<part>.jsonl, one JSON record per line; arrays of more than 4,096 words go to outDir/blobs as big-endian binary64.
% The driver contains no copy of GraphVar code and computes nothing: it calls GroupCommunity (the job behind the GUI's group-community
% buttons) with the arguments GraphVar_calc_GroupCommunity builds, GroupCommunity_nonpar_Q (the permutation test, with the arguments
% GraphVar_GroupCommunity_Plot_HZ builds from the files the job wrote), Compare_communities and randsample, and stores what they leave.
% Display-only and dialog stubs (drivers/p208/stubs, hzstubs, plotstubs) replace the calls that open a window; same-name wrappers
% (drivers/p208/wrap, wrapN) put the engine's seed into MATLAB's stream before each evaluation that draws (spec P2-08 section 8); arm E
% (drivers/p208/wrapE, common/p208_core_*) runs the engine's rule where it differs from GraphVar's on purpose (spec section 9), written
% from the spec's words. BCT 2019-03-03 is first on the path; the logged copy of modularity_und (tools/p208_make_logged.py) is in front of it.
% Parts: env  rs  cmp  g1 g1m g1g g1i g1r g1f g1d  g2  np np1k  g3  z  hz  big1 big2 big3 big4  conf   (spec section 11)
% conf (new): fresh confirmation inputs for two post-hoc rules, from its own kit p208_conf_in.json/.bin: randsample cases (the rs part's code) and
% two random-network-box jobs (the job code). Every blob file name carries the case id (<case>__<gv|gc|gvA|gvB|gcB>__<file>__<variable>.bin).
gvs = fullfile(gvDir, 'src');
if ~isfolder(outDir), mkdir(outDir); end
if ~isfolder(fullfile(outDir, 'blobs')), mkdir(fullfile(outDir, 'blobs')); end
out = fullfile(outDir, ['p208_' part '.jsonl']);
if isfile(out), delete(out); end
warning('off', 'backtrace');
warning('off', 'MATLAB:dispatcher:nameConflict');
addpath(fullfile(gvs, 'gui', 'helper'), fullfile(gvs, 'calc'), fullfile(gvs, 'gui'), gvs);
addpath(bctDir);
addpath(fullfile(gvs, 'ext', 'BCT'), '-end');
addpath(fullfile(gvs, 'ext'), '-end');
here = fileparts(mfilename('fullpath'));
D = struct('common', fullfile(here, 'p208', 'common'), 'stubs', fullfile(here, 'p208', 'stubs'), 'wrap', fullfile(here, 'p208', 'wrap'), ...
    'wrapN', fullfile(here, 'p208', 'wrapN'), 'wrapE', fullfile(here, 'p208r4', 'wrapE'), 'hzstubs', fullfile(here, 'p208', 'hzstubs'), ...
    'plotstubs', fullfile(here, 'p208', 'plotstubs'), 'logged', logDir, 'gvcl', fullfile(getenv_or(outDir), 'p208gvcl'), ...
    'common4', fullfile(here, 'p208r4', 'common'), 'wrapsel', fullfile(here, 'p208r4', 'wrapsel'));
inName = 'p208_r4_in';                                    % run 4: one kit for every part (tools/gen_p208_r4.py)
q = jsondecode(fileread(fullfile(inDir, [inName '.json'])));
X = readwords(fullfile(inDir, [inName '.bin']));
tmp = getenv('RUNNER_TEMP');
if isempty(tmp), tmp = outDir; end
ctx = struct('q', {q}, 'X', {X}, 'D', {D}, 'out', out, 'outDir', outDir, 'tmp', fullfile(tmp, ['p208r4work_' part]), 'bct', bctDir, 'gv', gvDir, ...
    'gvs', gvs, 'part', part);
global P208 P208O workspacePath running InterimResultsID root_path %#ok<NUSED>
P208 = struct('J', q.J, 'kNet', 0, 'kMeas', 0, 'depth', 0, 'unit', 0, 'log', {{}}, 'dlg', {{}}, 'dirs', {{}}, 'alg', 'Louvain', 'dd', struct(), ...
    'sel', [], 'subjC', {{}}, 'selUsed', {{}});
P208O = struct();
for nm = {'modularity_cOut_und', 'modularity_louvain_cOut_und', 'consensus_adapted_louvain', 'consensus_adapted_newman', 'randsample'}
    P208O.(nm{1}) = str2func(nm{1});
end
root_path = gvDir;
InterimResultsID = 'default';
addpath(D.common, D.stubs, D.wrap, D.wrapN, D.common4);
if isfolder(D.logged), addpath(D.logged); end
switch part
    case 'env4', do_env4(ctx);
    case {'np4', 'npe4', 'sel4', 'hz4'}
        do_jobs(ctx, part);
    otherwise, error('ref_p208_r4:part', 'unknown part %s', part);
end
if isfolder(ctx.tmp), rmdir(ctx.tmp, 's'); end
end

% ------------------------------------------------------------------------------------------------ setup helpers
function d = getenv_or(outDir)
t = getenv('RUNNER_TEMP');
if isempty(t), t = outDir; end
d = t;
end

function X = readwords(f)
fid = fopen(f, 'r', 'ieee-be');
if fid < 0, error('ref_p208:open', 'cannot open %s', f); end
u = fread(fid, Inf, '*uint64');
fclose(fid);
X = typecast(u, 'double');
X = X(:);
end

function set_arm(ctx, arm, signed, withSel)
% G: GraphVar's own group step. E: the engine's group step in front (wrapE); a signed job in arm E also gets GraphVar's copy of
% community_louvain in front of BCT's (copied at run time from the fetched GraphVar tree; its default objective is the signed one,
% P2-06 section 2.5).
% Run 4: wrapE is drivers/p208r4/wrapE; withSel (an arm-E GC2 job only) also puts drivers/p208r4/wrapsel in front of drivers/p208/wrap.
global P208
D = ctx.D;
for d = {D.wrapE, D.gvcl, D.wrapsel}
    if contains(path, d{1}), rmpath(d{1}); end
end
if strcmp(arm, 'E')
    addpath(D.wrapE);
    if withSel, addpath(D.wrapsel); end
    if signed
        if ~isfolder(D.gvcl), mkdir(D.gvcl); end
        copyfile(fullfile(ctx.gvs, 'ext', 'BCT', 'community_louvain.m'), fullfile(D.gvcl, 'community_louvain.m'));
        addpath(D.gvcl);
    end
end
rehash;
P208.arm = arm;
end

function reset_state(ctx)
global P208
P208.J = ctx.q.J; P208.kNet = 0; P208.kMeas = 0; P208.depth = 0; P208.unit = 0; P208.log = {}; P208.dlg = {};
P208.sel = []; P208.subjC = {}; P208.selUsed = {};      % run 4: the arm-E selection of the job, the helpers' stored C, its use log
p208_log('reset');
end

% ------------------------------------------------------------------------------------------------ records
function rec = newrec(caseId, part)
rec = struct('case', caseId, 'part', part, 'outputs', struct(), 'notes', struct());
end

function emit(out, outDir, rec)
% Run-dependent fields (rec.timing) go to outDir/timing_<part>.jsonl, which is not in outputs_sha256.txt (p208_*.jsonl only), so a
% group's records are byte-identical between jobs.
tm = [];
if isfield(rec, 'timing')
    tm = rec.timing;
    rec = rmfield(rec, 'timing');
end
f = fieldnames(rec.outputs);
o2 = struct();
for i = 1:numel(f)
    o2.(f{i}) = enc_plain(rec.outputs.(f{i}), outDir, rec.case, f{i});
end
rec.outputs = o2;
fid = fopen(out, 'a');
fprintf(fid, '%s\n', jsonencode(rec));
fclose(fid);
if ~isempty(tm)
    [~, nm] = fileparts(out);
    tm.case = rec.case;
    fid = fopen(fullfile(outDir, [strrep(nm, 'p208_', 'timing_') '.jsonl']), 'a');
    fprintf(fid, '%s\n', jsonencode(tm));
    fclose(fid);
end
end

function s = enc_plain(v, outDir, caseId, fld)
v = double(v);
if numel(v) > 4096
    name = sprintf('%s__%s.bin', regexprep(caseId, '[^A-Za-z0-9_-]', '_'), regexprep(fld, '[^A-Za-z0-9_-]', '_'));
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

function w = which_probe(ctx)
% which() of p208_dig, p208_log and every function p208_dig uses, taken just before p208_log('get'); the MATLAB root is
% replaced by <MATLAB>. 'shadowed' lists any name that is neither built-in nor under the MATLAB root (nor the driver folder for
% the two harness functions).
nm = {'p208_dig', 'p208_log', 'double', 'isempty', 'typecast', 'numel', 'sum', 'mod', 'isequal', 'size', 'mat2str', 'error'};
w = struct();
sh = {};
for k = 1:numel(nm)
    p = which(nm{k});
    p = strrep(clean(p, ctx), matlabroot, '<MATLAB>');
    w.(nm{k}) = p;
    isH = any(strcmp(nm{k}, {'p208_dig', 'p208_log'}));
    if isH, bad = isempty(strfind(p, '<DRV>')); else, bad = isempty(strfind(p, 'built-in')) && isempty(strfind(p, '<MATLAB>')); end
    if bad, sh{end+1} = nm{k}; end %#ok<AGROW>
end
w.shadowed = sh;
end

function p = clean(p, ctx)
p = strrep(p, ctx.bct, '<BCT>');
p = strrep(p, ctx.gv, '<GV>');
p = strrep(p, fileparts(mfilename('fullpath')), '<DRV>');
p = strrep(p, ctx.D.logged, '<LOGGED>');
end

function lg = fixlog(L)
lg = L;
end

function f = collect_dir(ctx, dirp, tag)
% every file in a folder: name, then every variable: class, size, words (a cell element by element)
% Run 4 (design section 4.2): a file whose name does not end in .mat is not loaded: its raw bytes are recorded as raw_n (the byte count)
% and raw_hex (one lower-case hex string), read with fread as uint8; no vars, no error. Over 1 MiB: raw_n and raw_error 'too large'.
d = dir(fullfile(dirp, '*'));
d = d(~[d.isdir]);
[~, ord] = sort({d.name});
d = d(ord);
f = {};
for k = 1:numel(d)
    e = struct('name', d(k).name, 'bytes_nonzero', double(d(k).bytes > 0));
    if ~endsWith(d(k).name, '.mat')
        f{end+1} = raw_entry(e, fullfile(d(k).folder, d(k).name), d(k).bytes); %#ok<AGROW>
        continue
    end
    try
        S = load(fullfile(d(k).folder, d(k).name));
        fn = fieldnames(S);
        e.vars = fn';
        for j = 1:numel(fn)
            e.(['v_' fn{j}]) = enc(ctx, S.(fn{j}), [tag '__' d(k).name], fn{j});
        end
    catch err
        e.error = errs(err);
    end
    f{end+1} = e; %#ok<AGROW>
end
end

function e = raw_entry(e, p, nbytes)
% run 4: the raw bytes of a saved file that is not a MAT file (no load)
if nbytes > 1048576
    e.raw_n = nbytes;
    e.raw_error = 'too large';
    return
end
fid = fopen(p, 'r');
if fid < 0
    e.raw_n = nbytes;
    e.raw_error = 'cannot open';
    return
end
u = fread(fid, Inf, '*uint8');
fclose(fid);
e.raw_n = numel(u);
if isempty(u)
    e.raw_hex = '';
else
    e.raw_hex = lower(reshape(dec2hex(u, 2)', 1, []));
end
end

% ------------------------------------------------------------------------------------------------ part env4 (run 4, design section 5)
function do_env4(ctx)
% One record (case id from the kit's env4.id): the window file's controls, by two routes. AS_READ, unscored. (1) load -mat: a depth-first
% walk of the saved figure structure over every node (children), recording for every node whose properties hold a Tag: Tag, Type (when
% stored), Style, String and Value (when present) and the list of stored property names. (2) openfig, always attempted: every uicontrol's
% Tag, Style, String, Value, Min, Max and Enable. openfig does not run the window's opening function, so these are the file's stored or
% default values. A failure of either route is recorded (load_error, openfig_error) and the part goes on.
rec = newrec(ctx.q.env4.id, 'env4');
f = fullfile(ctx.gvs, 'gui', 'GraphVar', 'GraphVar.fig');
fig = struct();
try
    S = load(f, '-mat');
    fn = fieldnames(S);
    fig.load_vars = fn';
    nodes = {};
    for i = 1:numel(fn)
        nodes = walk_fig(ctx, S.(fn{i}), nodes, rec.case);
    end
    fig.load_nodes = nodes;
    fig.load_count = numel(nodes);
catch err
    fig.load_error = errs(err);
end
h = [];
try
    h = openfig(f, 'new', 'invisible');
    u = findall(h, 'Type', 'uicontrol');
    c = cell(1, numel(u));
    for i = 1:numel(u)
        e = struct();
        for p = {'Tag', 'Style', 'String', 'Value', 'Min', 'Max', 'Enable'}
            e.(p{1}) = fig_val(ctx, get(u(i), p{1}), rec.case, sprintf('of%d_%s', i, p{1}));
        end
        c{i} = e;
    end
    fig.openfig_controls = c;
    fig.openfig_count = numel(u);
    close(h);
catch err2
    fig.openfig_error = errs(err2);
    try
        if ~isempty(h) && all(ishghandle(h)), delete(h); end
    catch
    end
end
fig.openfig_note = 'no OpeningFcn run';
rec.notes.fig = fig;
emit(ctx.out, ctx.outDir, rec);
end

function nodes = walk_fig(ctx, node, nodes, caseId)
% depth-first over the saved figure structure (as find_tag, but over every node); a node with a Tag in its properties is recorded
if ~isstruct(node), return; end
for m = 1:numel(node)
    nd = node(m);
    if isfield(nd, 'properties') && isstruct(nd.properties) && isfield(nd.properties, 'Tag')
        pr = nd.properties;
        e = struct('Tag', fig_val(ctx, pr.Tag, caseId, sprintf('ld%d_Tag', numel(nodes) + 1)));
        if isfield(nd, 'type'), e.Type = fig_val(ctx, nd.type, caseId, sprintf('ld%d_Type', numel(nodes) + 1)); end
        if isfield(pr, 'Style'), e.Style = fig_val(ctx, pr.Style, caseId, sprintf('ld%d_Style', numel(nodes) + 1)); end
        if isfield(pr, 'String'), e.String = fig_val(ctx, pr.String, caseId, sprintf('ld%d_String', numel(nodes) + 1)); end
        if isfield(pr, 'Value'), e.Value = fig_val(ctx, pr.Value, caseId, sprintf('ld%d_Value', numel(nodes) + 1)); end
        e.propnames = fieldnames(pr)';
        nodes{end+1} = e; %#ok<AGROW>
    end
    if isfield(nd, 'children')
        nodes = walk_fig(ctx, nd.children, nodes, caseId);
    end
end
end

function v = fig_val(ctx, x, caseId, fld)
% a property value as recorded: a character row as itself, anything else through enc (class, size, words or text or cells)
if ischar(x) && (isrow(x) || isempty(x))
    v = x;
else
    v = enc(ctx, x, caseId, fld);
end
end

% ------------------------------------------------------------------------------------------------ parts: env, rs, cmp
function do_env(ctx)
q = ctx.q;
rec = newrec('p208-env', 'env');
rec.notes.version = version;
rec.notes.lapack = version('-lapack');
rec.notes.blas = version('-blas');
rec.notes.J = q.J;
nm = {'GroupCommunity', 'GroupCommunity_nonpar_Q', 'Compare_communities', 'GraphVar_GroupCommunity_Plot_HZ', 'GraphVar_calc_GroupCommunity', ...
    'modularity_group_Newman', 'modularity_group_Louvain', 'modularity_cOut_und', 'modularity_louvain_cOut_und', 'consensus_adapted_newman', ...
    'consensus_adapted_louvain', 'consensus_und', 'agreement', 'partition_distance', 'module_degree_zscore', 'diversity_coef_sign', ...
    'community_louvain', 'modularity_und', 'null_model_und_sign', 'c_null_model_und_sign', 'randsample', 'strmatch', 'importSpreadsheet', ...
    'abs_rel_correct', 'getArgs', 'folder', 'GraphVarError', 'threshold_proportional', 'threshold_absolute', 'dlmcell', 'unique', 'dummyvar', ...
    'multiWaitbar', 'questdlg', 'errordlg', 'msgbox', 'uiwait', 'figure', 'hist', 'GraphVar_getDialogData', 'uigetdir'};
w = struct();
for k = 1:numel(nm), w.(nm{k}) = clean(which(nm{k}), ctx); end
rec.notes.which = w;
ex = struct();
for k = {'strmatch', 'randsample', 'dummyvar', 'c_null_model_und_sign', 'uigetdir', 'hist'}
    ex.(k{1}) = exist(k{1});
end
rec.notes.exist = ex;
try
    rec.notes.license_stats = license('test', 'Statistics_Toolbox');
catch err
    rec.notes.license_stats_error = errs(err);
end
% the initial values of the group-community controls of the GraphVar window, read from the figure file (a MAT file)
rec.notes.fig = fig_defaults(ctx, {'gamma', 'doZh', 'doMInVIn', 'BrainNet_vis', 'RandomNetwork_check', 'RandomNetwork_n'});
emit(ctx.out, ctx.outDir, rec);
% the logged copy of modularity_und returns the words of BCT's own (the nm6 battery proved it; checked again here on two graphs)
rec = newrec('p208-env-logged', 'env');
rec.notes.which_und = clean(which('modularity_und'), ctx);
try
    for g = 1:2
        n = 6 + 6 * g;
        W = zeros(n);
        for i = 1:n
            for j = i+1:n
                if mod(i * 7 + j * 3, 5) < 2 || floor((i - 1) / 3) == floor((j - 1) / 3)
                    W(i, j) = 1 + mod(i + j, 3) / 4; W(j, i) = W(i, j);
                end
            end
        end
        p208_log('reset');
        [C1, Q1] = modularity_und(W);
        S = p208_log('get');
        rmpath(ctx.D.logged);
        [C2, Q2] = modularity_und(W);
        addpath(ctx.D.logged);
        rec.notes.(sprintf('same_%d', g)) = double(isequal(C1, C2) && isequaln(Q1, Q2));
        rec.notes.(sprintf('eigcalls_%d', g)) = S.calls;
        rec.notes.(sprintf('eigkeys_%d', g)) = size(S.key, 1);
    end
catch err
    rec.error = errs(err);
end
emit(ctx.out, ctx.outDir, rec);
end

function r = fig_defaults(ctx, tags)
r = struct();
f = fullfile(ctx.gvs, 'gui', 'GraphVar', 'GraphVar.fig');
try
    S = load(f, '-mat');
    fn = fieldnames(S);
    root = S.(fn{1});
    for k = 1:numel(tags)
        hit = find_tag(root, tags{k});
        r.(tags{k}) = hit;
    end
    r.method = 'load -mat';
catch err
    r.load_error = errs(err);
    try
        h = openfig(f, 'new', 'invisible');
        for k = 1:numel(tags)
            o = findobj(h, 'Tag', tags{k});
            e = struct('found', numel(o));
            if ~isempty(o)
                e.String = get(o(1), 'String');
                e.Value = get(o(1), 'Value');
            end
            r.(tags{k}) = e;
        end
        close(h);
        r.method = 'openfig';
    catch err2
        r.openfig_error = errs(err2);
    end
end
end

function e = find_tag(node, tag)
% depth-first search of the saved figure structure for the object with the Tag; returns its String and Value properties
e = struct('found', 0);
if isstruct(node) && isfield(node, 'properties') && isstruct(node.properties) && isfield(node.properties, 'Tag') && ischar(node.properties.Tag) && strcmp(node.properties.Tag, tag)
    e.found = 1;
    if isfield(node.properties, 'String'), e.String = node.properties.String; end
    if isfield(node.properties, 'Value'), e.Value = node.properties.Value; end
    return
end
if isstruct(node) && isfield(node, 'children')
    ch = node.children;
    for i = 1:numel(ch)
        e = find_tag(ch(i), tag);
        if e.found, return; end
    end
end
end

function do_rs(ctx)
% randsample(1:c, c, false) against randperm(c, c) on the same seed: the permutation, the stream position after (the next four rand values)
global P208O
for k = 1:numel(ctx.q.rs)
    cs = ctx.q.rs(k);
    rec = newrec(cs.id, 'rs');
    c = cs.c;
    try
        rng(cs.seed, 'twister');
        a = P208O.randsample(1:c, c, false);
        rec.outputs.rs_perm = a;
        rec.outputs.rs_after = rand(1, 4);
    catch err
        rec.error = errs(err);
    end
    try
        rng(cs.seed, 'twister');
        b = randperm(c, c);
        rec.outputs.rp_perm = b;
        rec.outputs.rp_after = rand(1, 4);
    catch err
        rec.notes.rp_error = errs(err);
    end
    try
        rng(cs.seed, 'twister');
        a2 = P208O.randsample(c, c, false);
        rec.outputs.rs_scalar_perm = a2;
        rec.outputs.rs_scalar_after = rand(1, 4);
    catch err
        rec.notes.rs_scalar_error = errs(err);
    end
    emit(ctx.out, ctx.outDir, rec);
end
end

function do_cmp(ctx)
for k = 1:numel(ctx.q.cmp)
    cs = ctx.q.cmp(k);
    rec = newrec(cs.id, 'cmp');
    a = double(cs.a(:));
    b = double(cs.b(:));
    lastwarn('');
    try
        [A, B] = Compare_communities(a, b);
        rec.outputs.bl_fu = A;
        rec.outputs.fu_bl = B;
    catch err
        rec.error = errs(err);
    end
    [wmsg, wid] = lastwarn;
    rec.notes.lastwarn = struct('id', wid, 'msg', wmsg);
    emit(ctx.out, ctx.outDir, rec);
end
end

% ------------------------------------------------------------------------------------------------ jobs
function do_jobs(ctx, part)
J = ctx.q.jobs;
if isstruct(J), J = num2cell(J); end
for k = 1:numel(J)
    jb = J{k};
    if ~strcmp(jb.part, part), continue; end
    run_chain(ctx, jb);
end
end

function v = getf(jb, f, def)
if isfield(jb, f) && ~isempty(jb.(f)), v = jb.(f); else, v = def; end
end

function [wd, files, n, brain] = make_workspace(ctx, jb, setName, nsub, tag, withSheet)
q = ctx.q;
wd = fullfile(ctx.tmp, regexprep([jb.id tag], '[^A-Za-z0-9_-]', '_'));
if isfolder(wd), rmdir(wd, 's'); end
mkdir(fullfile(wd, 'results', 'default', 'GraphVars'));
mkdir(fullfile(wd, 'results', 'default', 'GroupCommunity'));
mkdir(fullfile(wd, 'subjects'));
brainSheet = 'brain.csv'; variableSheet = 'vars.csv'; %#ok<NASGU>
save(fullfile(wd, 'Workspace.mat'), 'brainSheet', 'variableSheet');
sets = q.sets.(setName);
n = sets.n;
subs = sets.subjects;
if isstruct(subs), subs = num2cell(subs); end
files = cell(1, nsub);
for i = 1:nsub
    sb = subs{i};
    if sb.nwin == 0
        R = reshape(ctx.X(sb.off + (1:n*n)), n, n);
        c = struct('R', R);
    else
        R = cell(1, sb.nwin);
        for w = 1:sb.nwin
            R{w} = reshape(ctx.X(sb.off + (w - 1) * n * n + (1:n*n)), n, n);
        end
        c = struct('R', {R}, 'is_dyn', 1);
    end
    files{i} = fullfile(wd, 'subjects', [sb.name '.mat']);
    save(files{i}, '-struct', 'c');
end
brain = ones(1, n);
mk = getf(jb, 'mask', []);
if ~isempty(mk), brain(mk) = 0; end
if withSheet
    lb = jb.labels;
    omit = getf(jb, 'omit', []);
    fid = fopen(fullfile(wd, 'vars.csv'), 'w');
    fprintf(fid, 'No;ID;%s\n', jb.field);
    for i = 1:nsub
        if any(omit == i), continue; end
        if iscell(lb), l = lb{i}; else, l = sprintf('%g', lb(i)); end
        fprintf(fid, '%d;%s;%s\n', i, subs{i}.name, l);
    end
    fclose(fid);
    % GroupCommunity (group type 2) loads <workspace>/ImportSettings.mat for userVar, the column of the subject name in the sheet (the 'ID'
    % column, 2); a GraphVar workspace has this file from its data import (run 50695535920: every GC2 job stopped at GroupCommunity line 318 without it).
    userVar = 2; %#ok<NASGU>
    save(fullfile(wd, 'ImportSettings.mat'), 'userVar');
end
end

function g = gamma_of(jb)
g = jb.gamma;
if ischar(g), g = NaN; end
end

function [res, lab, i1, i2, err] = call_group(ctx, jb, wd, files, brain, groupType, withSheet)
% GroupCommunity with the arguments GraphVar_calc_GroupCommunity builds; the thresholds, type and settings are the job's
global workspacePath running
workspacePath = wd;
running = 1;
nSub = numel(files);
thr = getf(jb, 'thr', 0);
thr = thr(:)';
nR = getf(jb, 'nRandom', 0);
tasks = folder('All Tasks', 1, 1, { ...
    folder('Create Shuffeld Subjects', 1, nSub), ...
    folder('Thresholds', 1, numel(thr), { ...
        folder('Types', 0, 2, { folder('Thresholding Subject', 1, nSub), folder('Randomize Subject', 1, nSub * max(nR, 1)) }), ...
        folder('Graph Function', 1, 1, { folder('Subject', 1, nSub) }) ...
    }) }).init();
res = []; lab = []; i1 = []; i2 = []; err = [];
selField = jb.selField;
try
    [res, ~, ~, lab, i1, i2] = GroupCommunity(thr, jb.thrType, brain, {{}, {}, {}, {}}, files, 'TaskPlaner', tasks, 'MatrixName', 'R', ...
        'FilePos', [1 4], 'DoRandom', jb.doRandom, 'nRandom', nR, 'RandomFunction', {jb.randFn}, 'RandomIterations', 3, ...
        'Smallworldness', 0, 'randomForType', [0 1], 'pValueField', 'PValMatrix', 'TestAgainstRandom', 0, 'DoShuffelRandom', 0, ...
        'NShuffelRandom', 0, 'Normalize', 0, 'RandomRaw', {'random_shuffle'}, 'RandomRawIter', 0, 'NoCorr', double(~withSheet), ...
        'InterimResult', 'default', 'weightAdjust_Thr', jb.wAdj, 'DynamicGraphVar', {'Summary: Variance over time'}, 'n_multislice', 1, ...
        'n_alpha', 1, gamma_of(jb), 'gamma', selField, groupType, jb.algo);
catch e
    err = errs(e);
end
end

function run_chain(ctx, jb)
% one scenario: the group job (and for two groups the second job or the permutation test), everything it leaves
% Run 4, arm-E GC2 (design section 6.2, R35, R41, R42): before anything is computed, p208_select gets the job's labels by file position
% (exact bytes, a cell of character rows) and inSheet (false at the kit's omit positions). GV:group:moreThanTwoLabels gives the refusal
% record (the error, counts [0 0], res 0, empty file lists; GroupCommunity is not called). Any other error of p208_select is not caught.
global P208
rec = newrec(jb.id, 'job');
emit(ctx.out, ctx.outDir, newrec([jb.id '-begin'], 'begin'));
kind = jb.kind;
withSheet = strcmp(kind, 'gc2');
arm = getf(jb, 'arm', 'G');
selOn = strcmp(arm, 'E') && strcmp(kind, 'gc2');
set_arm(ctx, arm, getf(jb, 'signed', 0), selOn);
reset_state(ctx);
P208.alg = ternary(jb.algo == 1, 'Louvain', 'Newman');
algName = P208.alg;
if selOn
    [selLabels, selIn] = sel_inputs(jb);
    try
        [labels2, idx] = p208_select(selLabels, selIn);
    catch e
        if ~strcmp(e.identifier, 'GV:group:moreThanTwoLabels'), rethrow(e); end
        rec.error = errs(e);
        rec.outputs.res = 0;
        rec.notes.counts = [P208.kNet P208.kMeas];
        rec.notes.wraplog = {};
        rec.notes.files_graphvars = {};
        rec.notes.files_group = {};
        rec.notes.sel_refused = 1;
        emit(ctx.out, ctx.outDir, rec);
        return
    end
    P208.sel = struct('labels', {labels2}, 'idx', {idx});
end
[wd, files, n, brain] = make_workspace(ctx, jb, jb.set, jb.nsub, '', withSheet);
rec.notes.path = struct('und', clean(which('modularity_und'), ctx), 'cl', clean(which('community_louvain'), ctx), ...
    'group', clean(which(['modularity_group_' algName]), ctx), 'cOut', clean(which('modularity_cOut_und'), ctx));
dfile = fullfile(wd, 'diary.txt');
diary(dfile); diary on;
lastwarn('');
t0 = tic;
gt = 1;
if strcmp(kind, 'gc2'), gt = 2; end
[res, lab, i1, i2, err] = call_group(ctx, jb, wd, files, brain, gt, withSheet);
if ~isempty(err), rec.error = err; end
rec.outputs.res = double(~isempty(res) && res);
if ~isempty(lab) && (ischar(lab) || iscell(lab) || isnumeric(lab))
    rec.notes.labels = lab_text(lab);
    rec.outputs.idx1 = double(i1(:));
    rec.outputs.idx2 = double(i2(:));
end
if selOn
    % run 4, arm E: the engine's groups are the record's indices (file positions, columns); GraphVar's own go to notes
    rec.notes.gv_idx1 = double(i1(:));
    rec.notes.gv_idx2 = double(i2(:));
    rec.notes.sel = struct('labels', {P208.sel.labels}, 'n1', numel(P208.sel.idx{1}), 'n2', numel(P208.sel.idx{2}));
    rec.notes.sel_used = P208.selUsed;
    rec.notes.sel_stored = numel(P208.subjC);
    rec.outputs.idx1 = double(P208.sel.idx{1}(:));
    rec.outputs.idx2 = double(P208.sel.idx{2}(:));
    i1 = P208.sel.idx{1};
    i2 = P208.sel.idx{2};
    lab = P208.sel.labels;
end
rec.timing = struct('seconds_x1000', round(1000 * toc(t0)));
[wmsg, wid] = lastwarn;
rec.notes.lastwarn = struct('id', wid, 'msg', wmsg);
rec.notes.dialogs = P208.dlg;
rec.notes.wraplog = fixlog(P208.log);
rec.notes.counts = [P208.kNet P208.kMeas];
rec.notes.files_graphvars = collect_dir(ctx, fullfile(wd, 'results', 'default', 'GraphVars'), [rec.case '__gv']);
rec.notes.files_group = collect_dir(ctx, fullfile(wd, 'results', 'default', 'GroupCommunity'), [rec.case '__gc']);
rec.notes.which_get = which_probe(ctx);
S = p208_log('get');
rec.outputs.eig_key = S.key;
rec.outputs.eig_n = S.n;
rec.outputs.eig_d = S.d;
rec.outputs.eig_v1 = S.v1;
rec.notes.eig = struct('calls', S.calls, 'conflicts', S.conflicts);
diary off;
emit(ctx.out, ctx.outDir, rec);
jobOK = isempty(err) && ~isempty(res) && res == 1;
if getf(jb, 'hz', 0) == 1 && jobOK && ~strcmp(kind, 'gc3')
    hz_call(ctx, jb, gt, wd, wd, files, brain, lab, i1, i2);
elseif strcmp(kind, 'gc2') && jobOK && ~isempty(getf(jb, 'np', []))
    run_np2(ctx, jb, wd, lab, i1, i2, algName);
elseif strcmp(kind, 'gc3') && jobOK
    run_gc3(ctx, jb, wd, algName);
end
if isfolder(wd) && ~strcmp(kind, 'gc3'), rmdir(wd, 's'); end
end

function t = ternary(c, a, b)
if c, t = a; else, t = b; end
end

function [labels, inSheet] = sel_inputs(jb)
% run 4 (R35, R41): the labels of the job's subjects by file position, each the kit's character row with its exact bytes (a numeric label
% as make_workspace writes it, %g); inSheet false at the omit positions, by the same test make_workspace uses for the sheet's rows
nsub = jb.nsub;
lb = jb.labels;
omit = getf(jb, 'omit', []);
labels = cell(1, nsub);
inSheet = true(1, nsub);
for i = 1:nsub
    if iscell(lb), labels{i} = lb{i}; else, labels{i} = sprintf('%g', lb(i)); end
    inSheet(i) = ~any(omit == i);
end
end

function s = lab_text(lab)
if ischar(lab), s = lab; return; end
if iscell(lab)
    s = cellfun(@(x) ternary(ischar(x), x, sprintf('%g', x)), lab, 'UniformOutput', false);
else
    s = sprintf('%g ', lab);
end
end

% ------------------------------------------------------------------------------------------------ the permutation test
function run_np2(ctx, jb, wd, lab, i1, i2, algName)
% GraphVar_GroupCommunity_Plot_HZ's steps for two groups, for each threshold: load the group files, assemble the arguments, call the
% permutation test. A load or call that fails is recorded and ends the scenario (Plot_HZ would stop there).
global P208
np = jb.np;
thr = getf(jb, 'thr', 0); thr = thr(:)';
if sum(thr) == 0, thr = 0; end
gl = cellfun(@num2str, lab, 'UniformOutput', false);
rp = fullfile(wd, 'results');
gv = fullfile(rp, 'default', 'GraphVars');
for it = 1:numel(thr)
    tt = num2str(thr(it) * 10);
    rec = newrec(sprintf('%s-np%d', jb.id, it), 'np');
    emit(ctx.out, ctx.outDir, newrec([rec.case '-begin'], 'begin'));
    q_vals = cell(2, 1); c_vals = cell(2, 1); hz = zeros(0, 4);
    try
        for g = 1:2
            base = fullfile(rp, 'default', 'GroupCommunity', [gl{g} '_modularity_group_' algName '_']);
            z = load([base 'Z-Score_' tt '_2.mat']);
            h = load([base 'Diversity_Pos_' tt '_2.mat']);
            c = load([base 'Affiliation_' tt '_2.mat']);
            qf = load([base 'Q_' tt '_2.mat']);
            if g == 1, hz = zeros(numel(h.Result), 4); hz(:, 1:2) = [h.Result(:), z.Result(:)]; else, hz(:, 3:4) = [h.Result(:), z.Result(:)]; end
            q_vals{g} = qf; c_vals{g} = c;
        end
    catch err
        rec.error = errs(err);
        emit(ctx.out, ctx.outDir, rec);
        return
    end
    if np.negz == 1, hz(hz == 0) = -0; end
    nperm = np.nperm;
    P208.unit = 0;
    lastwarn('');
    P208.log = {};
    if strcmp(np.core, 'G')
        addpath(ctx.D.plotstubs);
        try
            GroupCommunity_nonpar_Q({gv; gv}, fullfile(rp, 'default', 'GroupCommunity'), q_vals, nperm, 2, i1, i2, hz, c_vals, np.doZh, np.doMInVIn);
        catch err
            rec.error = errs(err);
        end
        rmpath(ctx.D.plotstubs);
        rehash;
    else
        try
            All = load(fullfile(gv, ['modularity_' ternary(strcmp(algName, 'Louvain'), 'louvain_', '') 'cOut_und_' tt '_2.mat']));
            S = p208_core_perm(All.Result(i1), All.Result(i2), nperm, ternary(strcmp(algName, 'Louvain'), 1, 0), np.doZh, np.doMInVIn, ...
                q_vals{1}.Result, q_vals{2}.Result, hz, c_vals{1}.Result, c_vals{2}.Result);
            fnm = fieldnames(S);
            for k = 1:numel(fnm)
                rec.outputs.(['core_' fnm{k}]) = S.(fnm{k});
            end
        catch err
            rec.error = errs(err);
        end
    end
    P208.unit = 0;
    [wmsg, wid] = lastwarn;
    rec.notes.lastwarn = struct('id', wid, 'msg', wmsg);
    rec.notes.wraplog = fixlog(P208.log);
    rec.notes.counts = [P208.kNet P208.kMeas];
    rec.notes.hz_in = enc(ctx, hz, rec.case, 'hz_in');
    rec.notes.files_graphvars = collect_dir(ctx, gv, [rec.case '__gv']);
    emit(ctx.out, ctx.outDir, rec);
    if isfield(rec, 'error') && ~isempty(fieldnames(rec.error)), return; end
end
end

function run_gc3(ctx, jb, wdA, algName)
% pre-calculated groups: a second group job (its own workspace and result folder), then Plot_HZ's steps for group_type 3
global P208
% the second group's job
jb2 = jb; jb2.id = [jb.id '-B']; jb2.set = jb.set2; jb2.nsub = jb.nsub2;
set_arm(ctx, getf(jb, 'arm', 'G'), 0, false);
reset_state(ctx);      % the second group's job is a job of its own: its counters start at 0 (spec section 8.4)
[wdB, filesB, ~, brainB] = make_workspace(ctx, jb2, jb2.set, jb2.nsub, '-B', false);
rec = newrec(jb2.id, 'job');
lastwarn('');
[res, lab, i1, i2, err] = call_group(ctx, jb2, wdB, filesB, brainB, 1, false); %#ok<ASGLU>
if ~isempty(err), rec.error = err; end
rec.outputs.res = double(~isempty(res) && res);
if ~isempty(lab) && (ischar(lab) || iscell(lab) || isnumeric(lab))   % as the first job's record (the prediction has the groups' indices)
    rec.notes.labels = lab_text(lab);
    rec.outputs.idx1 = double(i1(:));
    rec.outputs.idx2 = double(i2(:));
end
rec.notes.wraplog = fixlog(P208.log);
rec.notes.counts = [P208.kNet P208.kMeas];
rec.notes.files_graphvars = collect_dir(ctx, fullfile(wdB, 'results', 'default', 'GraphVars'), [rec.case '__gv']);
rec.notes.files_group = collect_dir(ctx, fullfile(wdB, 'results', 'default', 'GroupCommunity'), [rec.case '__gc']);
rec.notes.which_get = which_probe(ctx);
S = p208_log('get');
rec.outputs.eig_key = S.key; rec.outputs.eig_n = S.n; rec.outputs.eig_d = S.d; rec.outputs.eig_v1 = S.v1;
emit(ctx.out, ctx.outDir, rec);
if ~isempty(err) || isempty(res) || res ~= 1
    rmdir(wdA, 's'); rmdir(wdB, 's');
    return
end
if getf(jb, 'hz', 0) == 1
    hz_call(ctx, jb, 3, wdA, wdB, filesB, brainB, [], [], []);
    if isfolder(wdA), rmdir(wdA, 's'); end
    if isfolder(wdB), rmdir(wdB, 's'); end
    return
end
np = jb.np;
recn = newrec([jb.id '-np'], 'np');
emit(ctx.out, ctx.outDir, newrec([recn.case '-begin'], 'begin'));
dn = {fullfile(wdA, 'results', 'default'), fullfile(wdB, 'results', 'default')};
q_vals = cell(2, 1); c_vals = cell(2, 1); hz = zeros(0, 4);
gvd = cell(2, 1);
try
    for g = 1:2
        gdir = fullfile(dn{g}, 'GroupCommunity');
        z = load_one(gdir, ['*_modularity_group_' algName '_Z-Score_*.mat']);
        h = load_one(gdir, ['*_modularity_group_' algName '_Diversity_Pos_*.mat']);
        c = load_one(gdir, ['*_modularity_group_' algName '_Affiliation_*.mat']);
        qf = load_one(gdir, ['*_modularity_group_' algName '_Q_*.mat']);
        if g == 1, hz = zeros(numel(h.Result), 4); hz(:, 1:2) = [h.Result(:), z.Result(:)]; else, hz(:, 3:4) = [h.Result(:), z.Result(:)]; end
        q_vals{g} = qf; c_vals{g} = c;
        gvd{g} = fullfile(dn{g}, 'GraphVars');
    end
catch err
    recn.error = errs(err);
    emit(ctx.out, ctx.outDir, recn);
    rmdir(wdA, 's'); rmdir(wdB, 's');
    return
end
if np.negz == 1, hz(hz == 0) = -0; end
P208.unit = 0; P208.log = {}; P208.kNet = 0; P208.kMeas = 0;   % the permutation test of pre-calculated groups is a job of its own (spec section 8.4)
lastwarn('');
if strcmp(np.core, 'G')
    addpath(ctx.D.plotstubs);
    try
        GroupCommunity_nonpar_Q(gvd, dn{2}, q_vals, np.nperm, 3, 1, 2, hz, c_vals, np.doZh, np.doMInVIn);
    catch err
        recn.error = errs(err);
    end
    rmpath(ctx.D.plotstubs);
    rehash;
end
P208.unit = 0;
[wmsg, wid] = lastwarn;
recn.notes.lastwarn = struct('id', wid, 'msg', wmsg);
recn.notes.wraplog = fixlog(P208.log);
recn.notes.counts = [P208.kNet P208.kMeas];
recn.notes.hz_in = enc(ctx, hz, recn.case, 'hz_in');
recn.notes.files_graphvars_A = collect_dir(ctx, gvd{1}, [recn.case '__gvA']);
recn.notes.files_graphvars_B = collect_dir(ctx, gvd{2}, [recn.case '__gvB']);
emit(ctx.out, ctx.outDir, recn);
if isfolder(wdA), rmdir(wdA, 's'); end
if isfolder(wdB), rmdir(wdB, 's'); end
end

function S = load_one(d, pat)
f = dir(fullfile(d, pat));
S = load(fullfile(d, f.name));
end

% ------------------------------------------------------------------------------------------------ the Plot_HZ probe
function hz_call(ctx, jb, gtype, wdA, wdB, files, brain, lab, i1, i2)
% GraphVar_GroupCommunity_Plot_HZ run with display-only stubs (figures, tables, saveas) and two stubs that replace a read of the window:
% GraphVar_getDialogData returns the values the job was run with, uigetdir returns the job's result folders. Nothing in a stub computes.
global P208 workspacePath InterimResultsID
rec = newrec([jb.id '-hz'], 'hz');
emit(ctx.out, ctx.outDir, newrec([rec.case '-begin'], 'begin'));
thr = getf(jb, 'thr', 0); thr = thr(:)';
np = getf(jb, 'np', struct('nperm', 1, 'doZh', 1, 'doMInVIn', 1));
P208.dd = struct('thresholds', thr, 'doZh', np.doZh, 'doMInVIn', np.doMInVIn, 'BrainNet_vis', 0, 'brainD', brain);
nm = arrayfun(@(k) sprintf('R%d', k), 1:numel(brain), 'UniformOutput', false);
handles = struct('vpFiles', {files}, 'BrainMap', {nm});
workspacePath = wdA;
InterimResultsID = 'default';
addpath(ctx.D.hzstubs, ctx.D.plotstubs);
addpath(fullfile(ctx.gv, 'src', 'gui', 'GraphVar'), '-end');   % GraphVar_GroupCommunity_Plot_HZ lives here (the stubs come first on the path)
rehash;
P208.unit = 0; P208.log = {}; P208.dlg = {};
P208.dirs = {fullfile(wdA, 'results', 'default', 'GroupCommunity'), fullfile(wdB, 'results', 'default', 'GroupCommunity')};
lastwarn('');
pw = pwd;
try
    if gtype == 3
        GraphVar_GroupCommunity_Plot_HZ(handles, 0, 3, np.nperm);
    elseif gtype == 2
        GraphVar_GroupCommunity_Plot_HZ(handles, jb.algo, 2, np.nperm, lab, i1, i2);
    else
        GraphVar_GroupCommunity_Plot_HZ(handles, jb.algo, 1, 1, lab, i1, i2);
    end
catch err
    rec.error = errs(err);
end
cd(pw);
rmpath(ctx.D.hzstubs, ctx.D.plotstubs);
rmpath(fullfile(ctx.gv, 'src', 'gui', 'GraphVar'));
rehash;
P208.unit = 0;
[wmsg, wid] = lastwarn;
rec.notes.lastwarn = struct('id', wid, 'msg', wmsg);
rec.notes.dialogs = P208.dlg;
rec.notes.wraplog = fixlog(P208.log);
rec.notes.counts = [P208.kNet P208.kMeas];
rec.notes.files_graphvars = collect_dir(ctx, fullfile(wdA, 'results', 'default', 'GraphVars'), [rec.case '__gv']);
rec.notes.files_group = collect_dir(ctx, fullfile(wdA, 'results', 'default', 'GroupCommunity'), [rec.case '__gc']);
if gtype == 3
    rec.notes.files_graphvars_B = collect_dir(ctx, fullfile(wdB, 'results', 'default', 'GraphVars'), [rec.case '__gvB']);
    rec.notes.files_group_B = collect_dir(ctx, fullfile(wdB, 'results', 'default', 'GroupCommunity'), [rec.case '__gcB']);
end
emit(ctx.out, ctx.outDir, rec);
end
