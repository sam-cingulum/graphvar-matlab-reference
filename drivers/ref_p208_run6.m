function ref_p208_run6(bctDir, gvDir, inDir, outDir, part, logDir)
% P2-08 RUN 6 battery (R2026b; design lead-inbox/P208-RUN6-DESIGN-2026-12-22.md, rulings 107, 108, 110, 116, 117). A copy of
% drivers/ref_p208_run5.m (harness 3337908, which stays byte-identical) with these changes only: the kit is inDir/p208_run6_in.json and .bin
% (tools/gen_p208_run6.py); the parts are rs6 (do_rs) and rb6 as6 th6 rc6 pv6 sh6 md6 bg6 (do_jobs); make_workspace reads each subject at its
% own n, writes the p-value matrix PValMatrix beside R (pn above 0, noP 0) and, in a job with row_ids, writes the sheet from row_ids and
% row_labels; call_group passes a 1-by-0 threshold list when thrEmpty is 1; recW 1 puts the matrix recorder drivers/p208run6/wraprec in front
% (recording only) and the job record gets out:in_W_<k>, the first argument of helper call k; run_gc3 gives the second folder mask2;
% hz_call takes regionNames; rec.timing also for a direct call, the permutation test and the display step. The functions of the parts env,
% env4, env5 and cmp are not in this copy. Arm E is run 5's, unchanged. Run-5 header follows.
% P2-08 RUN 5 battery (R2026b; design lead-inbox/P208-RUN5-DESIGN-2026-12-22.md, rulings R58 to R80). A copy of drivers/ref_p208_r4.m
% (harness d6d75af1, which stays byte-identical) with these changes only: the kit is inDir/p208_run5_in.json and .bin
% (tools/gen_p208_run5.py) for every part; the parts are rz5 lab5 md5 env5; a job with labels_hex has its numeric labels built from those
% bits (label_bits, checked; P208:kit:labelBits stops the part) and written with the lossless text p208_num_text in the sheet and in the
% notes, never with the short general format; notes.label_hex holds the bits read; an arm-E two-group job whose labels are all numeric takes
% its groups from p208_select_num and its file names from p208_label_name (drivers/p208run5/common, written by @nim-spec-p208-26 from the
% spec's words only, design section 3.3) through the naming hook in drivers/p208run5/wrapE, with notes.e_names; run_gc3 has a core-E branch
% that calls drivers/p208/common/p208_core_perm (R75 (3), R77 (2)); do_env5 starts the window and records its controls (design section 5).
% Arm E uses drivers/p208run5/wrapE. A text-label job runs as in run 4. Run-4 header follows.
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
    'wrapN', fullfile(here, 'p208', 'wrapN'), 'wrapE', fullfile(here, 'p208run5', 'wrapE'), 'hzstubs', fullfile(here, 'p208', 'hzstubs'), ...
    'plotstubs', fullfile(here, 'p208', 'plotstubs'), 'logged', logDir, 'gvcl', fullfile(getenv_or(outDir), 'p208gvcl'), ...
    'common4', fullfile(here, 'p208r4', 'common'), 'wrapsel', fullfile(here, 'p208r4', 'wrapsel'), ...
    'common5', fullfile(here, 'p208run5', 'common'), 'wraprec', fullfile(here, 'p208run6', 'wraprec'));
inName = 'p208_run6_in';                                  % run 6: one kit for every part (tools/gen_p208_run6.py)
q = jsondecode(fileread(fullfile(inDir, [inName '.json'])));
X = readwords(fullfile(inDir, [inName '.bin']));
tmp = getenv('RUNNER_TEMP');
if isempty(tmp), tmp = outDir; end
ctx = struct('q', {q}, 'X', {X}, 'D', {D}, 'out', out, 'outDir', outDir, 'tmp', fullfile(tmp, ['p208run6work_' part]), 'bct', bctDir, 'gv', gvDir, ...
    'gvs', gvs, 'part', part);
global P208 P208O workspacePath running InterimResultsID root_path %#ok<NUSED>
P208 = struct('J', q.J, 'kNet', 0, 'kMeas', 0, 'depth', 0, 'unit', 0, 'log', {{}}, 'dlg', {{}}, 'dirs', {{}}, 'alg', 'Louvain', 'dd', struct(), ...
    'sel', [], 'subjC', {{}}, 'selUsed', {{}}, 'e_names', {{}}, 'e_calls', 0, 'recW', {{}});
P208O = struct();
for nm = {'modularity_cOut_und', 'modularity_louvain_cOut_und', 'consensus_adapted_louvain', 'consensus_adapted_newman', 'randsample'}
    P208O.(nm{1}) = str2func(nm{1});
end
root_path = gvDir;
InterimResultsID = 'default';
addpath(D.common, D.stubs, D.wrap, D.wrapN, D.common4, D.common5);
if isfolder(D.logged), addpath(D.logged); end
switch part
    case 'rs6', do_rs(ctx);
    case {'rb6', 'as6', 'th6', 'rc6', 'pv6', 'sh6', 'md6', 'bg6'}
        do_jobs(ctx, part);
    otherwise, error('ref_p208_run6:part', 'unknown part %s', part);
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

function set_arm(ctx, arm, signed, withSel, recW)
% G: GraphVar's own group step. E: the engine's group step in front (wrapE); a signed job in arm E also gets GraphVar's copy of
% community_louvain in front of BCT's (copied at run time from the fetched GraphVar tree; its default objective is the signed one,
% P2-06 section 2.5).
% Run 5: wrapE is drivers/p208run5/wrapE; withSel (an arm-E GC2 job only) also puts drivers/p208r4/wrapsel in front of drivers/p208/wrap.
% Run 6: recW 1 (an arm-G job only) puts the matrix recorder drivers/p208run6/wraprec in front of drivers/p208/wrap.
global P208
D = ctx.D;
if recW == 1 && ~strcmp(arm, 'G'), error('P208:kit:recW', 'the matrix recorder is for arm G only'); end
for d = {D.wrapE, D.gvcl, D.wrapsel, D.wraprec}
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
if recW == 1, addpath(D.wraprec); end
rehash;
P208.arm = arm;
end

function reset_state(ctx)
global P208
P208.J = ctx.q.J; P208.kNet = 0; P208.kMeas = 0; P208.depth = 0; P208.unit = 0; P208.log = {}; P208.dlg = {};
P208.sel = []; P208.subjC = {}; P208.selUsed = {};      % run 4: the arm-E selection of the job, the helpers' stored C, its use log
P208.e_names = {}; P208.e_calls = 0;                    % run 5: the naming hook's log and its count of the job's group calls
P208.recW = {};                                         % run 6: the matrix recorder's store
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

% ------------------------------------------------------------------------------------------------ part rs6
function do_rs(ctx)
% randsample(1:c, c, false) against randperm(c, c) on the same seed: the permutation, the stream position after (the next four rand values)
global P208O
for k = 1:numel(ctx.q.rs)
    cs = ctx.q.rs(k);
    rec = newrec(cs.id, 'rs');
    c = cs.c;
    t0 = tic;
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
    rec.timing = struct('seconds_x1000', round(1000 * toc(t0)));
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

function [x, isnum] = label_bits(jb)
% Run 5 (design section 1.2, R75 (4)): the numeric labels of a job, built from labels_hex (the 16 hex digits of each IEEE double; null for
% a text entry of a mixed column), never from the label text. isnum(i) is true where label i is numeric; x(i) is NaN where it is not. Two
% checks, each stopping the part with P208:kit:labelBits: the double's 64 bits are the kit's, and the kit's label text is its lossless text.
% A job without labels_hex has text labels only.
x = nan(1, jb.nsub);
isnum = false(1, jb.nsub);
hx = getf(jb, 'labels_hex', {});
if isempty(hx), return; end
if ~iscell(hx) || numel(hx) ~= jb.nsub || ~iscell(jb.labels) || numel(jb.labels) ~= jb.nsub
    error('P208:kit:labelBits', '%s: labels and labels_hex are not one entry per subject', jb.id);
end
for i = 1:jb.nsub
    if isempty(hx{i}), continue; end
    if ~ischar(hx{i}) || isempty(regexp(hx{i}, '^[0-9a-f]{16}$', 'once'))
        error('P208:kit:labelBits', '%s: labels_hex entry %d is not 16 hex digits', jb.id, i);
    end
    u = bitor(bitshift(uint64(hex2dec(hx{i}(1:8))), 32), uint64(hex2dec(hx{i}(9:16))));
    x(i) = hex2num(hx{i});
    isnum(i) = true;
    if typecast(x(i), 'uint64') ~= u
        error('P208:kit:labelBits', '%s: label %d has the bits %s, the kit has %s', jb.id, i, num2hex(x(i)), hx{i});
    end
    if ~strcmp(p208_num_text(x(i)), jb.labels{i})
        error('P208:kit:labelBits', '%s: label %d is written %s, the kit has %s', jb.id, i, p208_num_text(x(i)), jb.labels{i});
    end
end
end

function [wd, files, n, brain] = make_workspace(ctx, jb, setName, nsub, tag, withSheet)
% Run 6: each subject's matrix has its own n (sb.n); n and brain are the set's (the largest). pn above 0 and noP 0: PValMatrix, pn-by-pn, is
% saved beside R. With row_ids the sheet has exactly the rows row_ids, row_labels, in that order; labels is not read for it.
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
    ns = sb.n;
    if sb.nwin == 0
        R = reshape(ctx.X(sb.off + (1:ns*ns)), ns, ns);
        c = struct('R', R);
    else
        R = cell(1, sb.nwin);
        for w = 1:sb.nwin
            R{w} = reshape(ctx.X(sb.off + (w - 1) * ns * ns + (1:ns*ns)), ns, ns);
        end
        c = struct('R', {R}, 'is_dyn', 1);
    end
    if sb.pn > 0 && getf(jb, 'noP', 0) == 0
        c.PValMatrix = reshape(ctx.X(sb.poff + (1:sb.pn*sb.pn)), sb.pn, sb.pn);
    end
    files{i} = fullfile(wd, 'subjects', [sb.name '.mat']);
    save(files{i}, '-struct', 'c');
end
brain = ones(1, n);
mk = getf(jb, 'mask', []);
if ~isempty(mk), brain(mk) = 0; end
if withSheet
    fid = fopen(fullfile(wd, 'vars.csv'), 'w');
    fprintf(fid, 'No;ID;%s\n', jb.field);
    if isfield(jb, 'row_ids')
        if ~iscell(jb.row_ids) || ~iscell(jb.row_labels) || numel(jb.row_ids) ~= numel(jb.row_labels)
            error('P208:kit:rows', '%s: row_ids and row_labels are not two text lists of equal length', jb.id);
        end
        for i = 1:numel(jb.row_ids)
            % one text per row: fprintf stops at the first conversion that has no data, so an empty label would lose the line end
            fprintf(fid, '%s', [sprintf('%d;', i) jb.row_ids{i} ';' jb.row_labels{i} newline]);
        end
    else
        lb = jb.labels;
        omit = getf(jb, 'omit', []);
        [lx, lnum] = label_bits(jb);
        for i = 1:nsub
            if any(omit == i), continue; end
            if lnum(i), l = p208_num_text(lx(i)); elseif iscell(lb), l = lb{i}; else, l = p208_num_text(lb(i)); end
            fprintf(fid, '%d;%s;%s\n', i, subs{i}.name, l);
        end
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
% Run 6: thrEmpty 1 passes a 1-by-0 list (getf would give its default); the task tree, which shows progress only, is then built for 1 threshold
global workspacePath running
workspacePath = wd;
running = 1;
nSub = numel(files);
if getf(jb, 'thrEmpty', 0) == 1
    thr = zeros(1, 0);
else
    thr = getf(jb, 'thr', 0);
    thr = thr(:)';
end
nR = getf(jb, 'nRandom', 0);
tasks = folder('All Tasks', 1, 1, { ...
    folder('Create Shuffeld Subjects', 1, nSub), ...
    folder('Thresholds', 1, max(numel(thr), 1), { ...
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
% Run 5 (design section 3.3): when every label is numeric, p208_select_num gets the doubles instead and the two values' names are
% p208_label_name's; the hook in drivers/p208run5/wrapE then gives the k-th group call group k.
global P208
rec = newrec(jb.id, 'job');
emit(ctx.out, ctx.outDir, newrec([jb.id '-begin'], 'begin'));
kind = jb.kind;
withSheet = strcmp(kind, 'gc2');
arm = getf(jb, 'arm', 'G');
selOn = strcmp(arm, 'E') && strcmp(kind, 'gc2');
set_arm(ctx, arm, getf(jb, 'signed', 0), selOn, getf(jb, 'recW', 0));
reset_state(ctx);
P208.alg = ternary(jb.algo == 1, 'Louvain', 'Newman');
algName = P208.alg;
[lx, lnum] = label_bits(jb);
if any(lnum), rec.notes.label_hex = reshape(jb.labels_hex, 1, []); end
numOn = selOn && all(lnum);
if selOn
    [selLabels, selIn] = sel_inputs(jb);
    try
        if numOn
            [g1, g2, v1, v2] = p208_select_num(lx, selIn);
            idx = {g1, g2};
            labels2 = {p208_label_name(v1), p208_label_name(v2)};
        else
            [labels2, idx] = p208_select(selLabels, selIn);
        end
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
    if numOn, P208.sel.values = [v1 v2]; end      % run 5: the mark of a numeric-label job for the hook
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
    if numOn, rec.notes.e_names = P208.e_names; end
    rec.outputs.idx1 = double(P208.sel.idx{1}(:));
    rec.outputs.idx2 = double(P208.sel.idx{2}(:));
    i1 = P208.sel.idx{1};
    i2 = P208.sel.idx{2};
    lab = P208.sel.labels;
end
rec.timing = struct('seconds_x1000', round(1000 * toc(t0)));
rec = put_recW(rec);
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

function rec = put_recW(rec)
% run 6: the matrix recorder's store as out:in_W_<k>, k the helper call's position in the job; nothing when the recorder is off
global P208
for k = 1:numel(P208.recW)
    rec.outputs.(sprintf('in_W_%d', k)) = P208.recW{k};
end
end

function t = ternary(c, a, b)
if c, t = a; else, t = b; end
end

function [labels, inSheet] = sel_inputs(jb)
% run 4 (R35, R41): the labels of the job's subjects by file position, each the kit's character row with its exact bytes (a numeric label
% as make_workspace writes it, p208_num_text); inSheet false at the omit positions, by the same test make_workspace uses for the sheet's rows
nsub = jb.nsub;
lb = jb.labels;
omit = getf(jb, 'omit', []);
labels = cell(1, nsub);
inSheet = true(1, nsub);
for i = 1:nsub
    if iscell(lb), labels{i} = lb{i}; else, labels{i} = p208_num_text(lb(i)); end
    inSheet(i) = ~any(omit == i);
end
end

function s = lab_text(lab)
if ischar(lab), s = lab; return; end
if iscell(lab)
    s = cellfun(@one_text, lab, 'UniformOutput', false);
else
    s = [one_text(lab) ' '];
end
end

function s = one_text(x)
% run 5: a character value as it is, numbers by p208_num_text (joined by one space), anything else by its class name
if ischar(x)
    s = x;
elseif isnumeric(x) || islogical(x)
    s = strjoin(arrayfun(@(v) p208_num_text(double(v)), x(:)', 'UniformOutput', false), ' ');
else
    s = ['<' class(x) '>'];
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
    t0 = tic;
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
    rec.timing = struct('seconds_x1000', round(1000 * toc(t0)));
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
if ~isempty(getf(jb, 'mask2', [])), jb2.mask = jb.mask2; end      % run 6: the second folder's own region mask
set_arm(ctx, getf(jb, 'arm', 'G'), 0, false, getf(jb, 'recW', 0));
reset_state(ctx);      % the second group's job is a job of its own: its counters start at 0 (spec section 8.4)
[wdB, filesB, ~, brainB] = make_workspace(ctx, jb2, jb2.set, jb2.nsub, '-B', false);
rec = newrec(jb2.id, 'job');
lastwarn('');
[res, lab, i1, i2, err] = call_group(ctx, jb2, wdB, filesB, brainB, 1, false); %#ok<ASGLU>
if ~isempty(err), rec.error = err; end
rec.outputs.res = double(~isempty(res) && res);
if ~isempty(lab) && (ischar(lab) || iscell(lab) || isnumeric(lab))   % as the first job's record
    rec.notes.labels = lab_text(lab);
    rec.outputs.idx1 = double(i1(:));
    rec.outputs.idx2 = double(i2(:));
end
rec = put_recW(rec);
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
t0 = tic;
if strcmp(np.core, 'G')
    addpath(ctx.D.plotstubs);
    try
        GroupCommunity_nonpar_Q(gvd, dn{2}, q_vals, np.nperm, 3, 1, 2, hz, c_vals, np.doZh, np.doMInVIn);
    catch err
        recn.error = errs(err);
    end
    rmpath(ctx.D.plotstubs);
    rehash;
else
    % run 5, core E (R75 (3), R77 (2)): the engine's permutation test on the two jobs' per-subject partitions, as run_np2 calls it
    try
        pat = ['modularity_' ternary(strcmp(algName, 'Louvain'), 'louvain_', '') 'cOut_und_*.mat'];
        A1 = load_only(gvd{1}, pat, 1);
        A2 = load_only(gvd{2}, pat, 2);
        S = p208_core_perm(reshape(A1.Result, 1, []), reshape(A2.Result, 1, []), np.nperm, ternary(strcmp(algName, 'Louvain'), 1, 0), ...
            np.doZh, np.doMInVIn, q_vals{1}.Result, q_vals{2}.Result, hz, c_vals{1}.Result, c_vals{2}.Result);
        fnm = fieldnames(S);
        for k = 1:numel(fnm)
            recn.outputs.(['core_' fnm{k}]) = S.(fnm{k});
        end
    catch err
        recn.error = errs(err);
    end
end
recn.timing = struct('seconds_x1000', round(1000 * toc(t0)));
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

function S = load_only(d, pat, g)
% run 5: load the one file of group g that matches pat; any other number of files is a harness error
f = dir(fullfile(d, pat));
if numel(f) ~= 1
    error('P208:gc3:cOutFiles', 'group %d: %d files match %s, exactly 1 is needed', g, numel(f), pat);
end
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
nm = reshape(getf(jb, 'regionNames', {}), 1, []);          % run 6: the kit's region names, 1-by-N
if isempty(nm), nm = arrayfun(@(k) sprintf('R%d', k), 1:numel(brain), 'UniformOutput', false); end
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
t0 = tic;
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
rec.timing = struct('seconds_x1000', round(1000 * toc(t0)));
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
