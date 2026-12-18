function part_env(ctx)
% G3 battery, part env (H7). Follows the spec wording only: P2-11 section 5 (the env facts over all 129 menu rows, F0, and the part inj), with
% section 4.1 (community_louvain, signed-only wrapper), section 4.2 (small-world propensity at job level), section 4.3 (arm E item wrappers),
% section 3.6 items 3 and 4 (branch log, item guard log) and section 6 (H7); P2-10 section 8 (the env part) and section 4 (faithfulness
% against direct calls). Called as part_env(ctx) by ref_g3.m for the step 'env'; nothing numerical of its own: it records facts, and it
% compares a wrapper's words with a direct call of the original the driver captured (global P210O) after the same rng. Records written to
% ctx.out through g3_record: g3-env0, g3-envB, g3-envW (part env), then the inj records (part inj). Every record has a non-empty outputs
% (g3_step fails a part with none); the text facts are in notes. A compared call that raises is data (notes), not a record error.
% ctx fields used: menu, D, out, outDir, bct, gv. Inputs of the inj part are built here by closed formulas (no stream is drawn for them).
% Erratum E1 (P2-11 v0.2d, end of section 4.2, points 4 and 5; H7): g3-env0 also records which -all of small_world_propensity as the job path
% has it (the driver stops before this part if the list is not the seeding wrapper, then GraphVar's file), and which nanmean and which -all
% nanmean (whether nanmean resolves on the runner is unmeasured; the record answers it). Every path in these records goes through clean_path.
global P210 G3LV
P210.J = 1218;                               % the part's own job constant (the seeds of the inj part are mod(J + 2^31 + k' - 1, 2^32))
run_rec(ctx, 'g3-env0', 'env', @(r) rec_env0(ctx, r));
run_rec(ctx, 'g3-envB', 'env', @(r) rec_list(ctx, r, 1));
run_rec(ctx, 'g3-envW', 'env', @(r) rec_list(ctx, r, 2));
inj_h5(ctx);
inj_h4(ctx);
inj_h3(ctx);
G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0, 'first', '');
P210.kNet = 0; P210.kMeas = 0; P210.depth = 0; P210.log = {};
end

% ------------------------------------------------------------------------------------------------ records
function run_rec(ctx, id, part, builder)
rec = g3_record('new', id, part);
try
    rec = builder(rec);
catch err
    rec.error = g3_record('errs', err);
end
emit_rec(ctx, rec);
end

function emit_rec(ctx, rec)
if isempty(fieldnames(rec.outputs)), rec.outputs.failed = double(isfield(rec, 'error')); end
g3_record('emit', ctx.out, ctx.outDir, rec);
end

% ------------------------------------------------------------------------------------------------ env0 (section 5)
function rec = rec_env0(ctx, rec)
rec.notes.version = version;
rec.notes.release_text = version('-release');
try
    v = ver('matlab');
    rec.notes.ver = struct('Name', v(1).Name, 'Version', v(1).Version, 'Release', v(1).Release, 'Date', v(1).Date);
catch err
    rec.notes.ver_error = g3_record('errs', err);
end
try
    r = matlabRelease;
    rec.notes.matlab_release = struct('Release', char(r.Release), 'Update', double(r.Update));
catch err
    rec.notes.matlab_release_error = g3_record('errs', err);
end
ip = NaN;
try
    txt = evalc('ipv = isParallel;');
    ip = double(ipv);
    rec.notes.isParallel_text = g3_record('clip', txt, 600);
catch err
    rec.notes.isParallel_error = g3_record('errs', err);
end
rec.outputs.isParallel = ip;
names = {'graphallshortestpaths', 'community_louvain'};
rec.outputs.exist_job_path = [exist(names{1}), exist(names{2})];      % with the wrapper folders on the path, as every job runs
rec.outputs.exist_bare_path = bare_exist(ctx, names);                 % with the wrapper folders taken off (section 4.2: 0 expected for the first)
rec.notes.exist_names = names;
fl = getFunctions(0);
rec.outputs.list_sizes = [size(fl{1}, 1), size(fl{2}, 1)];
% the path, in order, with the first folder of each group (wrapper folders, BCT 2019, GraphVar's folders, GraphVar's bundled BCT)
parts = strsplit(path, pathsep);
pp = cellfun(@strip_sep, parts, 'UniformOutput', false);
gvs = fullfile(ctx.gv, 'src');
D = ctx.D;
grp = {'wrapper', {D.g3wrapE, D.wrapE, D.g3wrapG, D.wrapG}; 'bct2019', {ctx.bct}; ...
    'graphvar', {fullfile(gvs, 'gui', 'helper'), fullfile(gvs, 'calc'), fullfile(gvs, 'gui'), gvs}; ...
    'graphvar_bundled_bct', {fullfile(gvs, 'ext', 'BCT')}};
first = nan(1, size(grp, 1));
for k = 1:size(grp, 1), first(k) = first_idx(pp, grp{k, 2}); end
rec.outputs.path_first = first;
rec.notes.path_first_groups = grp(:, 1)';
fixed = {D.g3wrapE, D.wrapE, D.g3wrapG, D.wrapG, D.g3stubs, D.stubs, D.g3common, D.common, D.g3, ctx.bct, fullfile(gvs, 'gui', 'helper'), ...
    fullfile(gvs, 'calc'), fullfile(gvs, 'gui'), gvs, fullfile(gvs, 'ext', 'BCT')};
idx = nan(1, numel(fixed));
for k = 1:numel(fixed), idx(k) = first_idx(pp, fixed(k)); end
rec.outputs.path_index = idx;
rec.notes.path_index_folders = cellfun(@(s) clean_path(s, ctx), fixed, 'UniformOutput', false);
rec.outputs.path_length = numel(parts);
rec.notes.path = cellfun(@(s) clean_path(s, ctx), parts, 'UniformOutput', false);
rec = env_e1(ctx, rec);
% the digests of the archives the workflow fetched (next to the unpacked folders)
zb = fullfile(fileparts(strip_sep(ctx.bct)), '2019_03_03_BCT.zip');
zg = fullfile(fileparts(strip_sep(ctx.gv)), 'GraphVar_2.03a.zip');
hb = sha256_file(zb);
hg = sha256_file(zg);
rec.outputs.archive_digest_found = [double(~isempty(hb)), double(~isempty(hg))];
rec.notes.archive_sha256 = struct('bct_2019_03_03', hb, 'graphvar_2_03a', hg);
end

function rec = env_e1(ctx, rec)
% E1 point 4 (P2-11 v0.2d section 4.2): the which -all list of small_world_propensity, in path order, through clean_path. E1 point 5: which and
% which -all of nanmean (GraphVar's function calls it; GraphVar's tree does not hold it, so it must come from MATLAB's own toolboxes).
% Each part is guarded: a failure is data in notes, and the other fields are still written.
try
    w = which_list('small_world_propensity');
    rec.outputs.swp_n_which = numel(w);
    rec.notes.swp_which_all = cellfun(@(s) clean_path(s, ctx), w, 'UniformOutput', false);
catch err
    rec.outputs.swp_n_which = NaN;
    rec.notes.swp_which_all_error = g3_record('errs', err);
end
try
    w = which_list('nanmean');
    rec.outputs.nanmean_n_which = numel(w);
    rec.notes.nanmean_which_all = cellfun(@(s) clean_path(s, ctx), w, 'UniformOutput', false);
    rec.notes.nanmean_which = clean_path(which('nanmean'), ctx);
    rec.outputs.nanmean_exist = exist('nanmean');
catch err
    rec.outputs.nanmean_n_which = NaN;
    rec.outputs.nanmean_exist = NaN;
    rec.notes.nanmean_which_error = g3_record('errs', err);
end
end

function w = which_list(name)
% which -all as a cell row of char ({} when the name resolves to nothing)
w = which(name, '-all');
if ischar(w), w = {w}; end
w = w(:)';
end

function e = bare_exist(ctx, names)
% exist() of each name with every driver folder taken off the path; the path is put back exactly
p0 = path;
parts = strsplit(p0, pathsep);
dirs = cellfun(@strip_sep, struct2cell(ctx.D), 'UniformOutput', false);
keep = ~ismember(cellfun(@strip_sep, parts, 'UniformOutput', false), dirs);
e = zeros(1, numel(names));
try
    path(strjoin(parts(keep), pathsep));
    rehash;
    for k = 1:numel(names), e(k) = exist(names{k}); end
catch err
    path(p0);
    rehash;
    rethrow(err);
end
path(p0);
rehash;
if ~strcmp(path, p0), error('g3:env:path', 'the path was not restored'); end
end

function h = sha256_file(f)
h = '';
if ~isfile(f), return; end
try
    [st, out] = system(sprintf('sha256sum "%s"', f));
    if st == 0
        tok = regexp(out, '^([0-9a-f]{64})', 'tokens', 'once');
        if ~isempty(tok), h = tok{1}; return; end
    end
catch
end
try
    md = java.security.MessageDigest.getInstance('SHA-256');
    fid = fopen(f, 'r');
    b = fread(fid, Inf, '*uint8');
    fclose(fid);
    md.update(typecast(b, 'int8'));
    d = typecast(md.digest, 'uint8');
    h = lower(reshape(dec2hex(d, 2)', 1, []));
catch
end
end

% ------------------------------------------------------------------------------------------------ envB, envW (section 5)
function rec = rec_list(ctx, rec, L)
% one record per list: the rows of getFunctions(0) as the job path calls it, one entry per position
letter = 'BW';
letter = letter(L);
fl = getFunctions(0);
col = fl{L};
n = size(col, 1);
menu = ctx.menu;
classes = {'wrapper', 'bct2019', 'graphvar-helper', 'graphvar-bundled-bct', 'graphvar-other', 'none', 'other'};
label = cell(1, n); fn = cell(1, n); which_all = cell(1, n); cls = cell(1, n); first_file = cell(1, n);
kit_arm = cell(1, n); kit_cls = cell(1, n); nerr = cell(1, n);
type = nan(1, n); ex = nan(1, n); nwhich = zeros(1, n); cidx = nan(1, n); nres = nan(1, n); nori = nan(1, n);
by_file = nan(1, n); lab_len = nan(1, n); kit_eq = nan(1, n);
diffusion = {};
for i = 1:n
    lab = col{i, 1};
    if isstring(lab), lab = char(lab); end
    f = col{i, 2};
    if isstring(f), f = char(f); end
    if ~ischar(lab), lab = ''; end
    if ~ischar(f), f = ''; end
    label{i} = lab;
    fn{i} = f;
    lab_len(i) = numel(lab);
    ty = col{i, 3};
    if isnumeric(ty) && isscalar(ty), type(i) = double(ty); end
    nerr{i} = '';
    w = {};
    if ~isempty(f)
        ex(i) = exist(f);
        try
            w = which(f, '-all');
            if ischar(w), w = {w}; end
            w = w(:)';
        catch err
            nerr{i} = ['which: ' err.message];
        end
    end
    nwhich(i) = numel(w);
    which_all{i} = cellfun(@(s) clean_path(s, ctx), w, 'UniformOutput', false);
    if isempty(w) || ex(i) == 0
        cls{i} = 'none';
        first_file{i} = '';
    else
        cls{i} = classify(w{1}, ctx);
        [~, nm, xt] = fileparts(w{1});
        first_file{i} = [nm xt];
        by_file(i) = double(strcmp(nm, f));
    end
    cidx(i) = find(strcmp(classes, cls{i}));
    % nargin(fn) as the path resolves it (a wrapper declares varargin: -1) and of the original, the first entry that is not a driver folder
    if ex(i) ~= 0
        try
            nres(i) = nargin(f);
        catch err
            nerr{i} = [nerr{i} ' nargin(fn): ' err.message];
        end
        for j = 1:numel(w)
            if ~strcmp(classify(w{j}, ctx), 'wrapper') && ~strncmp(w{j}, 'built-in', 8)
                try
                    nori(i) = nargin(w{j});
                catch err
                    nerr{i} = [nerr{i} ' nargin(file): ' err.message];
                end
                break
            end
        end
    end
    m = find(strcmp({menu.list}, letter) & [menu.pos] == i, 1);
    kit_arm{i} = '';
    kit_cls{i} = '';
    if ~isempty(m)
        kit_eq(i) = double(strcmp(menu(m).fn, f));
        kit_arm{i} = menu(m).arm;
        kit_cls{i} = menu(m).cls;
    end
    if strncmp(f, 'diffusion_efficiency_adapted_', 29)
        diffusion{end + 1} = struct('pos', i, 'fn', f, 'type', type(i)); %#ok<AGROW>
    end
end
rec.outputs.pos = 1:n;
rec.outputs.type = type;
rec.outputs.label_length = lab_len;
rec.outputs.exist = ex;
rec.outputs.n_which = nwhich;
rec.outputs.class_index = cidx;
rec.outputs.nargin_resolved = nres;
rec.outputs.nargin_original = nori;
rec.outputs.resolves_by_file_name = by_file;
rec.outputs.kit_fn_equal = kit_eq;
rec.notes.list = letter;
rec.notes.class_names = classes;
rec.notes.label = label;
rec.notes.fn = fn;
rec.notes.which_all = which_all;
rec.notes.class = cls;
rec.notes.resolved_file = first_file;
rec.notes.kit_arm = kit_arm;
rec.notes.kit_cls = kit_cls;
rec.notes.errors = nerr;
rec.notes.diffusion_rows = diffusion;
% the facts section 5 closes: the clustering item's position against small-world propensity's, and the refused rows' functions
cid = 'M14';
if L == 2, cid = 'M65'; end
pc = NaN;
ps = NaN;
r1 = find(strcmp({menu.list}, letter) & strcmp({menu.id}, cid), 1);
if ~isempty(r1)
    q = find(strcmp(fn, menu(r1).fn), 1);
    if ~isempty(q), pc = q; end
end
r2 = find(strcmp({menu.list}, letter) & strcmp({menu.cls}, 'swp'), 1);
if ~isempty(r2)
    q = find(strcmp(fn, menu(r2).fn), 1);
    if ~isempty(q), ps = q; end
end
rec.outputs.clustering_and_swp_positions = [pc, ps];
rec.notes.clustering_id = cid;
refused = {};
for i = find(strcmp({menu.list}, letter) & strcmp({menu.arm}, 'X'))
    k = menu(i).pos;
    refused{end + 1} = struct('pos', k, 'id', menu(i).id, 'kit_fn', menu(i).fn, 'exist', ex(k), 'class', cls{k}); %#ok<AGROW>
end
rec.notes.refused_rows = refused;
end

function c = classify(p, ctx)
% the class of a folder entry of which: wrapper (any folder of the driver), bct2019, graphvar-helper, graphvar-bundled-bct, graphvar-other, other
D = ctx.D;
gvs = fullfile(ctx.gv, 'src');
c = 'other';
if strncmp(p, 'built-in', 8), return; end
dr = struct2cell(D);
for k = 1:numel(dr)
    if inside(p, dr{k}), c = 'wrapper'; return; end
end
if inside(p, ctx.bct), c = 'bct2019'; return; end
if inside(p, fullfile(gvs, 'ext', 'BCT')), c = 'graphvar-bundled-bct'; return; end
if inside(p, fullfile(gvs, 'gui', 'helper')), c = 'graphvar-helper'; return; end
if inside(p, ctx.gv), c = 'graphvar-other'; end
end

function t = inside(p, d)
d = strip_sep(d);
t = strncmp(p, [d filesep], numel(d) + 1);
end

function s = strip_sep(s)
while numel(s) > 1 && (s(end) == '/' || s(end) == '\')
    s = s(1:end - 1);
end
end

function i = first_idx(pp, dirs)
dirs = cellfun(@strip_sep, dirs, 'UniformOutput', false);
j = find(ismember(pp, dirs));
if isempty(j), i = NaN; else, i = min(j); end
end

function p = clean_path(p, ctx)
p = strrep(p, strip_sep(ctx.gv), '<GV>');
p = strrep(p, strip_sep(ctx.bct), '<BCT>');
p = strrep(p, fileparts(ctx.D.g3), '<DRV>');
p = strrep(p, matlabroot, '<MATLABROOT>');
end

% ------------------------------------------------------------------------------------------------ inj: shared pieces
function s = inj_seed()
% the seed of a drawing evaluation at k' = 7 (counters fixed at kNet 4, kMeas 6 as P2-10's inj part): mod(J + 2^31 + k' - 1, 2^32)
global P210
s = mod(P210.J + 2^31 + 6, 2^32);
end

function reset_counters()
global P210
P210.kNet = 4;
P210.kMeas = 6;
P210.depth = 0;
P210.log = {};
P210.guard_passed = 0;
end

function k = kout(fh, cap)
% the number of outputs to request: those the original declares, at least 1 and at most cap
try
    k = nargout(fh);
catch
    k = 1;
end
if k < 0, k = -k - 1; end
k = min(max(k, 1), cap);
end

function [o, err] = callk(fh, k, args)
o = cell(1, k);
err = [];
try
    [o{1:k}] = fh(args{:});
catch e
    err = e;
    o = {};
end
end

function t = same_words(a, b)
t = 0;
if numel(a) ~= numel(b), return; end
for i = 1:numel(a)
    if ~same1(a{i}, b{i}), return; end
end
t = 1;
end

function t = same1(x, y)
if (isnumeric(x) || islogical(x)) && (isnumeric(y) || islogical(y))
    t = strcmp(class(x), class(y)) && isequal(size(x), size(y)) && isequal(wordsof(x), wordsof(y));
else
    t = isequaln(x, y);
end
end

function u = wordsof(x)
v = double(x(:));
if ~isreal(v), v = [real(v); imag(v)]; end
u = typecast(v, 'uint64');
end

function v = numw(x)
% a returned value as stored words (a complex value as its real parts, then its imaginary parts)
v = double(x);
if ~isreal(v), v = [real(v(:)); imag(v(:))]; end
end

function rec = put_outs(rec, pre, o)
for i = 1:numel(o)
    if isnumeric(o{i}) || islogical(o{i})
        rec.outputs.(sprintf('%s%d', pre, i)) = numw(o{i});
    else
        rec.notes.(sprintf('%s%d_class', pre, i)) = class(o{i});
    end
end
end

function e = err_note(err)
e = '';
if ~isempty(err), e = g3_record('errs', err); end
end

function rec = compare_pair(ctx, rec, wrapped, direct, k, args_w, args_d, seed) %#ok<INUSL>
% one wrapped call and one direct call of the original, each after rng(seed, 'twister'): outputs, the four next rand values, the counters
global P210
reset_counters();
item0 = P210.item_e;
rng(seed, 'twister');
[ow, ew] = callk(wrapped, k, args_w);
s = rng;
aw = rand(1, 4);
rng(s);
lg = P210.log;
guard_w = P210.guard_passed;
counts_w = [P210.kNet P210.kMeas];
item_same = isequaln(item0, P210.item_e);
rng(seed, 'twister');
P210.depth = 1;       % the direct call is one evaluation, as inside a wrapped call (P2-10 section 4: the direct reference at depth 1)
[od, ed] = callk(direct, k, args_d);
P210.depth = 0;
ad = rand(1, 4);
rec = put_outs(rec, 'wrapped_', ow);
rec = put_outs(rec, 'direct_', od);
rec.outputs.ran_wrapped_direct = [double(isempty(ew)), double(isempty(ed))];
rec.outputs.out_equal = same_words(ow, od);
rec.outputs.after_wrapped = aw;
rec.outputs.after_direct = ad;
rec.outputs.after_equal = double(isequal(typecast(aw, 'uint64'), typecast(ad, 'uint64')));
rec.outputs.error_equal = double(strcmp(getid(ew), getid(ed)) && strcmp(getmsg(ew), getmsg(ed)));
rec.outputs.counts_after_wrapped = counts_w;
rec.outputs.nlog = numel(lg);
rec.outputs.guard_passed = guard_w;
rec.outputs.item_e_unchanged = double(item_same);
rec.notes.seed = seed;
rec.notes.error_wrapped = err_note(ew);
rec.notes.error_direct = err_note(ed);
rec.notes.n_outputs_requested = k;
if ~isempty(lg)
    e = lg{1};
    rec.outputs.seed_logged = e.seed;
    rec.outputs.k_logged = e.k;
    if ~isempty(e.after)
        rec.outputs.after_logged = e.after;
        rec.outputs.after_logged_equal = double(isequal(typecast(e.after, 'uint64'), typecast(ad, 'uint64')));
    end
    rec.notes.log_entry = g3_record('log', lg(1));
end
end

function s = getid(e)
s = '';
if ~isempty(e), s = e.identifier; end
end

function s = getmsg(e)
s = '';
if ~isempty(e), s = e.message; end
end

% ------------------------------------------------------------------------------------------------ inj inputs (closed formulas)
function W = synth(n)
% a symmetric weighted graph with weights in (0, 1], zero diagonal; n = 0 gives the empty matrix
if n == 0, W = zeros(0, 0); return; end
[I, J] = ndgrid(1:n, 1:n);
P = mod((I + J) .* (I .* J + 3), 17);
W = (P / 16) .* (P > 0 & mod(P, 2) == 0);
W(1:n + 1:end) = 0;
end

function W = synth_signed(n)
% the same graph with some weights made negative (symmetrically); at least one negative entry when n >= 2
W = synth(n);
[I, J] = ndgrid(1:n, 1:n);
neg = mod(I + J + I .* J, 3) == 0 & W ~= 0;
W(neg) = -W(neg);
if ~any(W(:) < 0) && n >= 2
    W(1, 2) = -0.5;
    W(2, 1) = -0.5;
end
end

function A = synth_dir(n)
% a directed graph: some lower-triangle entries of the symmetric one are removed
A = synth(n);
[I, J] = ndgrid(1:n, 1:n);
A(I > J & mod(I + J, 4) == 0) = 0;
end

% ------------------------------------------------------------------------------------------------ inj H5: community_louvain (section 4.1)
function inj_h5(ctx)
global G3LV
cases = {};      % kind, n, args-builder tag
for n = [0 1 3 10 30 100 268 379]
    cases(end + 1, :) = {'nonneg', n, 'a1', NaN}; %#ok<AGROW>
    if n <= 100, gam = [0.5 1 2]; else, gam = 2; end
    for g = gam, cases(end + 1, :) = {'nonneg', n, 'a2', g}; end %#ok<AGROW>
end
for n = [30 100]
    cases(end + 1, :) = {'nonneg', n, 'a3', 1}; %#ok<AGROW>
    cases(end + 1, :) = {'nonneg', n, 'a4', 1}; %#ok<AGROW>
end
for n = [8 30]
    cases(end + 1, :) = {'signed', n, 'a1', NaN}; %#ok<AGROW>
end
for n = [8 30 100 379]
    for g = [1 2], cases(end + 1, :) = {'signed', n, 'a2', g}; end %#ok<AGROW>
end
for c = 1:size(cases, 1)
    [kind, n, form, g] = cases{c, :};
    if strcmp(kind, 'signed'), W = synth_signed(n); else, W = synth(n); end
    switch form
        case 'a1', args_w = {W}; args_d = {W};
        case 'a2', args_w = {W, g}; args_d = {W, g};
        case 'a3', args_w = {W, g, []}; args_d = args_w;
        otherwise, args_w = {W, g, [], 'negative_asym'}; args_d = args_w;
    end
    if any(W(:) < 0) && any(strcmp(form, {'a1', 'a2'}))
        gg = 1;
        if strcmp(form, 'a2'), gg = g; end
        args_d = {W, gg, [], 'negative_asym'};     % what section 4.1 says the wrapper calls on a signed W
    end
    id = sprintf('g3-inj-cl-%s-n%d-%s', kind, n, form);
    if strcmp(form, 'a2') || strcmp(form, 'a3') || strcmp(form, 'a4'), id = sprintf('%s-g%s', id, strrep(num2str(g), '.', 'p')); end
    rec = g3_record('new', id, 'inj');
    try
        G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0, 'first', '');
        orig = @(varargin) local_original('community_louvain', varargin{:});
        wrapped = @(varargin) feval('community_louvain', varargin{:});
        rec = compare_pair(ctx, rec, wrapped, orig, 2, args_w, args_d, inj_seed());
        rec.outputs.n = n;
        rec.outputs.has_negative = double(any(W(:) < 0));
        rec.outputs.n_args = numel(args_w);
        rec.outputs.gamma = g;
        rec.outputs.lv = [G3LV.signed G3LV.pass G3LV.pass3];
        rec.notes.branch_first = G3LV.first;
        rec.notes.kind = kind;
        rec.notes.which = clean_path(which('community_louvain'), ctx);
    catch err
        rec.error = g3_record('errs', err);
    end
    emit_rec(ctx, rec);
end
end

function varargout = local_original(name, varargin)
% a direct call of the handle the driver captured before any wrapper folder went on the path
global P210O
[varargout{1:max(nargout, 1)}] = P210O.(name)(varargin{:});
end

% ------------------------------------------------------------------------------------------------ inj H4: small-world propensity (section 4.2)
function inj_h4(ctx)
global P210 P210O
swp_orig = @(varargin) local_original('small_world_propensity', varargin{:});
swp_wrap = @(varargin) feval('small_world_propensity', varargin{:});
k = 1;
try
    k = kout(P210O.small_world_propensity, 5);
catch
end
ins = {};
for n = [10 20 30], ins(end + 1, :) = {n, synth(n), 'sym'}; end %#ok<AGROW>
ins(end + 1, :) = {12, triu(synth(12), 1), 'one-way'};       % one-way edges only: an asymmetric input
for r = 1:size(ins, 1)
    [n, W, shape] = ins{r, :};
    for form = {'bin', 'wei'}
        if strcmp(form{1}, 'bin'), M = double(W ~= 0); args = {M, 'bin'}; else, M = W; args = {W}; end
        rec = g3_record('new', sprintf('g3-inj-swp-%s-n%d-%s', form{1}, n, strrep(shape, '-', '')), 'inj');
        try
            txt = '';
            reset_counters();
            txt = evalc('rec = compare_pair(ctx, rec, swp_wrap, swp_orig, k, args, args, inj_seed());');
            rec.outputs.input = M;                 % the input words, for the P2-05 model's comparison (the scorer's)
            rec.outputs.n = n;
            rec.outputs.one_way = double(strcmp(shape, 'one-way'));
            rec.notes.printed = g3_record('clip', txt, 600);
            rec.notes.form = form{1};
            rec.notes.which = clean_path(which('small_world_propensity'), ctx);
        catch err
            rec.error = g3_record('errs', err);
        end
        emit_rec(ctx, rec);
    end
end
% the same-name stand-in on its own: it draws nothing and logs nothing (section 4.2 item 1)
rec = g3_record('new', 'g3-inj-swp-standin-n12', 'inj');
try
    reset_counters();
    W = synth(12);
    L = 1 ./ W;
    s0 = rng;
    D = graphallshortestpaths(L);
    s1 = rng;
    rec.outputs.lengths = L;
    rec.outputs.distances = D;
    rec.outputs.state_unchanged = double(isequal(s0, s1));
    rec.outputs.nlog = numel(P210.log);
    rec.outputs.counts_after = [P210.kNet P210.kMeas];
    rec.notes.which = clean_path(which('graphallshortestpaths'), ctx);
catch err
    rec.error = g3_record('errs', err);
end
emit_rec(ctx, rec);
% an empty input passes through unseeded and uncounted
rec = g3_record('new', 'g3-inj-swp-empty', 'inj');
try
    P210.kNet = 0; P210.kMeas = 0; P210.depth = 0; P210.log = {};
    rng(7, 'twister');
    s0 = rng;
    ee = [];
    try
        small_world_propensity(zeros(0, 0));
    catch ee
    end
    s1 = rng;
    rec.outputs.state_same = double(isequal(s0, s1));
    rec.outputs.counts_after = [P210.kNet P210.kMeas];
    rec.outputs.nlog = numel(P210.log);
    rec.notes.empty_log = g3_record('log', P210.log);
    rec.notes.error = err_note(ee);
catch err
    rec.error = g3_record('errs', err);
end
emit_rec(ctx, rec);
% a nested call logs once: the wrapper's evaluation calls the wrapper again (the inner call passes through)
rec = g3_record('new', 'g3-inj-swp-nested', 'inj');
try
    P210.kNet = 0; P210.kMeas = 0; P210.depth = 0; P210.log = {};
    Wb = double(synth(10) ~= 0);
    inner = @(varargin) small_world_propensity(varargin{:});
    ee = [];
    try
        p210_call('small_world_propensity', 'meas', inner, 1, Wb, 'bin');
    catch ee
    end
    rec.outputs.counts_after = [P210.kNet P210.kMeas];
    rec.outputs.nlog = numel(P210.log);
    rec.notes.nested_log = g3_record('log', P210.log);
    rec.notes.error = err_note(ee);
catch err
    rec.error = g3_record('errs', err);
end
emit_rec(ctx, rec);
end

% ------------------------------------------------------------------------------------------------ inj H3: the 22 arm E item wrappers (section 4.3)
function inj_h3(ctx)
global P210 P210O
% name, directed matrix (1) or symmetric (0), weighted list (1) or binary list (0); section 1.4's names, each called from the driver
tab = {'degrees_dir', 1, 0; 'degrees_dir', 1, 1; 'strengths_dir', 1, 1; 'get_components', 1, 0; 'charpath_B', 0, 0; 'charpath_B_ecc', 0, 0; ...
    'charpath_B_radius', 0, 0; 'charpath_B_diameter', 0, 0; 'nodalpath_bin', 0, 0; 'matching_ind_Min', 0, 0; 'matching_ind_Mout', 0, 0; ...
    'matching_ind_Mall', 0, 0; 'rich_club_bu2', 0, 0; 'rich_club_bd2', 1, 0; 'cost_efficiency_relative_bin', 0, 0; 'charpath_W', 0, 1; ...
    'nodalpath_wei', 0, 1; 'charpath_W_ecc', 0, 1; 'charpath_W_radius', 0, 1; 'charpath_W_diameter', 0, 1; 'rich_club_wu2', 0, 1; ...
    'rich_club_wd2', 1, 1; 'cost_efficiency_relative_wei', 0, 1};
for r = 1:size(tab, 1)
    name = tab{r, 1};
    if tab{r, 2}, W = synth_dir(12); else, W = synth(12); end
    if ~tab{r, 3}, W = double(W ~= 0); end
    args = {W};
    if any(strcmp(name, {'cost_efficiency_relative_bin', 'cost_efficiency_relative_wei'})), args = {W, 0.5}; end   % CalcVars passes the threshold
    id = sprintf('g3-inj-h3-%s', name);
    if tab{r, 3} && any(strcmp(name, {'degrees_dir'})), id = [id '-weighted']; end
    rec = g3_record('new', id, 'inj');
    try
        wrapped = @(varargin) feval(name, varargin{:});
        direct = P210O.(name);
        k = kout(direct, 5);
        rec = compare_pair(ctx, rec, wrapped, direct, k, args, args, inj_seed());
        rec.outputs.directed = double(tab{r, 2});
        rec.outputs.weighted = double(tab{r, 3});
        rec.outputs.input = W;
        rec.notes.which = clean_path(which(name), ctx);
        rec.notes.item_e_after = P210.item_e;
    catch err
        rec.error = g3_record('errs', err);
    end
    emit_rec(ctx, rec);
end
end
