function ref_negzero3(bctDir, gvDir, kitDir, outDir, part)
% Third negative-zero battery (R2026b); a copy of drivers/ref_negzero2.m with the names changed (function, record file negzero3_<part>.jsonl, record negzero3-env) and ONE added part, `shuf` (direct calls of GraphVar's random_shuffle on the kit's raw matrices; no G3 job). Question (graphvar-spec/P1-01-negzero.md v1.0, the second-battery brief of 20 Dec 2026): for every menu
% item that GraphVar 2.03a's own job runs, does a negative zero in the thresholded matrix the item receives change a word the item stores?
% It follows the spec wording only and contains no copy of GraphVar or BCT code. It is the G3 driver's path (drivers/ref_g3.m: P2-10 section 1.2,
% P2-11 section 4.1 to 4.3 and erratum E1; the 35 captured names, the wrapper folders in the order g3/wrapE, p210/wrapE, g3/wrapG, p210/wrapG, the
% stubs and the common folders) with three differences:
%   1. the kit is the one tools/gen_negzero3.py writes (a G3 kit: schema g3-jobs-1; every job is a Z job on subjects that hold -0 words or its E
%      job on the same matrices with every -0 replaced by +0, same J, same item list). Each job is run by drivers/g3/g3_job.m, unchanged.
%   2. recording wrappers (drivers/negzero2/nz2_log.m, files written at the start of the part): for each menu function that no G3 or P2-10 wrapper
%      covers, a same-name function that logs the matrix the item receives (every word for up to 1,600 words; the counts of -0 words, +0 zeros and
%      nonzero words and the digest of drivers/p210/common/p210_dig.m above that) and then calls the original through the handle captured before
%      the folder went on the path. It computes nothing and changes no output. The items G3's wrappers cover log their inputs as G3's wrappers
%      do (P2-11 section 3.6 item 4: kind, size, digest of the input; the digest sums the 16-bit halves of the words, so it holds every zero's sign).
%   3. no timing, no session pairing, no part fn or inj. The part env records the versions and the path (a short form of drivers/g3/part_env.m).
% Output: outDir/negzero2_<part>.jsonl, one record per line (a begin record, then the job's record of P2-11 section 3.6 with notes.nzlog added);
% arrays of more than 4,096 words go to outDir/blobs, named after the job (g3_record). The scratch folder is RUNNER_TEMP/nz2work (on disk).
% The helper functions below the line are the ones of ref_g3.m, unchanged (same repository).
gvs = fullfile(gvDir, 'src');
if ~isfolder(outDir), mkdir(outDir); end
g3_record('blobs_reset');   % a name written twice in a part stops the run (g3:record:blob_twice)
out = fullfile(outDir, ['negzero3_' part '.jsonl']);
if isfile(out), delete(out); end
warning('off', 'backtrace');
warning('off', 'MATLAB:dispatcher:nameConflict');
addpath(fullfile(gvs, 'gui', 'helper'), fullfile(gvs, 'calc'), fullfile(gvs, 'gui'), gvs);
addpath(bctDir);
addpath(fullfile(gvs, 'ext', 'BCT'), '-end');
addpath(fullfile(gvs, 'ext', 'Network Community Toolbox'), '-end');   % E1 point 1
here = fileparts(mfilename('fullpath'));
check_swp_file(gvDir, bctDir, here);   % E1 point 2
D = struct('g3', fullfile(here, 'g3'), 'g3stubs', fullfile(here, 'g3', 'stubs'), 'g3common', fullfile(here, 'g3', 'common'), ...
    'g3wrapE', fullfile(here, 'g3', 'wrapE'), 'g3wrapG', fullfile(here, 'g3', 'wrapG'), 'stubs', fullfile(here, 'p210', 'stubs'), ...
    'common', fullfile(here, 'p210', 'common'), 'wrapE', fullfile(here, 'p210', 'wrapE'), 'wrapG', fullfile(here, 'p210', 'wrapG'), ...
    'nz2', fullfile(here, 'negzero2'));
q = normalise_kit(jsondecode(fileread(fullfile(kitDir, 'jobs.json'))));
tmpRoot = getenv('RUNNER_TEMP');
if isempty(tmpRoot), tmpRoot = fullfile(outDir, 'work'); end
tmp = fullfile(tmpRoot, 'nz2work');
ctx = struct('q', q, 'menu', q.menu, 'kit', kitDir, 'D', D, 'out', out, 'outDir', outDir, 'tmp', tmp, 'bct', bctDir, 'gv', gvDir, ...
    'part', part, 'role', '');
global P210 P210O G3LV NZ2 workspacePath running %#ok<NUSED>
P210 = struct('J', 0, 'kNet', 0, 'kMeas', 0, 'depth', 0, 'log', {{}}, 'dlg', {{}}, 'warn', {{}}, 'nwb', 0, 'arm', '', ...
    'guard_passed', 0, 'item_e', struct(), 'item_e_empty', struct());
G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0, 'first', '');
capture_originals(D, gvDir, bctDir);   % E1 point 3: checked capture, before any wrapper folder is on the path
addpath(D.g3, D.g3common, D.common, D.g3stubs, D.stubs);
addpath(D.g3wrapE, D.wrapE, D.g3wrapG, D.wrapG);
rehash;
check_swp_order(D, gvDir, bctDir);   % E1 point 4
NZ2 = struct('log', {{}}, 'k', 0, 'orig', struct(), 'names', {{}});
if ~isfolder(tmp), mkdir(tmp); end
install_recorders(ctx);
if strcmp(part, 'env')
    nz2_env(ctx);
    if isfolder(tmp), rmdir(tmp, 's'); end
    return
end
prow = [];
for k = 1:numel(q.parts)
    if strcmp(q.parts{k}.name, part), prow = q.parts{k}; end
end
if isempty(prow), error('nz2:part', 'the kit has no part named %s', part); end
if isfield(prow, 'calls') && ~isempty(prow.calls)
    nz3_shuffle(ctx, prow);   % part shuf: direct calls, no job
    if isfolder(tmp), rmdir(tmp, 's'); end
    return
end
for k = 1:numel(prow.jobs)
    job = find_job(q, prow.jobs{k});
    g3_record('emit', out, outDir, g3_record('new', [job.id '-begin'], 'begin'));
    NZ2.log = {};
    NZ2.k = 0;
    rng(job.J, 'twister');   % the stream of a randomiser no wrapper seeds (GraphVar never seeds): the Z job and its E job start from the same state
    rec = g3_job(ctx, job);
    rec.notes.nzcalls = NZ2.k;
    rec.notes.nzlog = NZ2.log;
    g3_record('emit', out, outDir, rec);
end
if isfolder(tmp), rmdir(tmp, 's'); end
end

function nz3_shuffle(ctx, prow)
% part shuf (battery 3, item 6 of the brief). For each call of the part: the raw matrix R of the named subject (g3_input 'subject', the words of the kit with every
% -0 kept), then rng(seed, 'twister'), out = random_shuffle(R, 0) (GraphVar's own helper; P2-05 section 4 step 5: the shuffled copies of a job are made by exactly this
% call, whose second argument is the job's RandomRawIter = 0), then after = rand(1, 4). The record holds R, out and after as words. Nothing is computed here.
q = ctx.q;
for k = 1:numel(prow.calls)
    c = [];
    for j = 1:numel(q.fn_calls)
        if strcmp(q.fn_calls{j}.id, prow.calls{k}), c = q.fn_calls{j}; end
    end
    if isempty(c), error('nz3:shuf:call', 'part %s lists call %s, which the kit does not have', prow.name, prow.calls{k}); end
    g3_record('emit', ctx.out, ctx.outDir, g3_record('new', [c.id '-begin'], 'begin'));
    rec = g3_record('new', c.id, 'shuf');
    S = q.sets.(c.set);
    subj = g3_input('subject', ctx.kit, S, S.subjects{c.subject});
    rec.notes.set = c.set;
    rec.notes.subject = c.subject;
    rec.notes.seed = c.seed;
    rec.outputs.input = subj.R;
    try
        rng(c.seed, 'twister');
        out = random_shuffle(subj.R, 0);
        after = rand(1, 4);
        rec.outputs.out = out;
        rec.outputs.after = after;
    catch err
        rec.error = g3_record('errs', err);
    end
    rec.notes.which = g3_record('path', which('random_shuffle'), ctx);
    g3_record('emit', ctx.out, ctx.outDir, rec);
end
end

function install_recorders(ctx)
% Recording wrappers for the menu functions that no wrapper folder covers. The handles are taken now, with every wrapper folder already on the
% path, so each is the function the job would call; then one same-name file per name is written to a folder on disk and put first on the path.
global NZ2
D = ctx.D;
folders = {D.g3wrapE, D.wrapE, D.g3wrapG, D.wrapG};
names = {};
for k = 1:numel(ctx.menu)
    m = ctx.menu(k);
    if ~any(strcmp(m.cls, {'executable', 'swp'})), continue; end
    names{end + 1} = m.fn; %#ok<AGROW>
end
names = unique(names);
keep = {};
for k = 1:numel(names)
    covered = false;
    for f = 1:numel(folders)
        if exist(fullfile(folders{f}, [names{k} '.m']), 'file') == 2, covered = true; end
    end
    if ~covered, keep{end + 1} = names{k}; end %#ok<AGROW>
end
drv = norm_dir(fileparts(D.g3));
bad = {};
for k = 1:numel(keep)
    h = str2func(keep{k});
    f = '';
    try
        s = functions(h);
        if isfield(s, 'file') && ischar(s.file), f = s.file; end
    catch
        f = '';
    end
    if isempty(f) || strncmp(f, [drv filesep], numel(drv) + 1)
        bad{end + 1} = keep{k}; %#ok<AGROW>
    else
        NZ2.orig.(keep{k}) = h;
    end
end
if ~isempty(bad)
    error('nz2:capture:unbound', '%d of %d recorded names do not resolve to a GraphVar or BCT file: %s', numel(bad), numel(keep), strjoin(bad, ', '));
end
rd = fullfile(ctx.tmp, 'rec');
if isfolder(rd), rmdir(rd, 's'); end
mkdir(rd);
for k = 1:numel(keep)
    fid = fopen(fullfile(rd, [keep{k} '.m']), 'w');
    fprintf(fid, 'function varargout = %s(varargin)\n', keep{k});
    fprintf(fid, '%% negative-zero battery 2: same-name recording wrapper (drivers/ref_negzero2.m). Logs the matrix the item receives, then calls the original.\n');
    fprintf(fid, 'global NZ2\n');
    fprintf(fid, 'try\n    nz2_log(''%s'', varargin);\ncatch\nend\n', keep{k});
    fprintf(fid, '[varargout{1:max(nargout, 1)}] = NZ2.orig.%s(varargin{:});\n', keep{k});
    fprintf(fid, 'end\n');
    fclose(fid);
end
NZ2.names = keep;
addpath(D.nz2);
addpath(rd);
rehash;
badp = {};
for k = 1:numel(keep)
    if ~same_file(which(keep{k}), fullfile(rd, [keep{k} '.m'])), badp{end + 1} = keep{k}; end %#ok<AGROW>
end
if ~isempty(badp)
    error('nz2:path:recorder', 'the recording wrapper is not first on the path for: %s', strjoin(badp, ', '));
end
end

function nz2_env(ctx)
% the part env: versions, the recorded names, and which -all of the names the job path resolves specially (E1 points 4 and 5)
global NZ2
rec = g3_record('new', 'negzero3-env', 'env');
rec.notes.version = version;
rec.notes.release_text = version('-release');
rec.notes.lapack = version('-lapack');
rec.notes.blas = version('-blas');
rec.notes.recorded = NZ2.names;
rec.notes.n_menu = numel(ctx.menu);
w = which('small_world_propensity', '-all');
if ischar(w), w = {w}; end
rec.notes.swp_which_all = cellfun(@(s) g3_record('path', s, ctx), w(:)', 'UniformOutput', false);
w = which('nanmean', '-all');
if ischar(w), w = {w}; end
rec.notes.nanmean_which_all = cellfun(@(s) g3_record('path', s, ctx), w(:)', 'UniformOutput', false);
tab = {};
for k = 1:numel(ctx.menu)
    m = ctx.menu(k);
    if ~any(strcmp(m.cls, {'executable', 'swp'})), continue; end
    w = which(m.fn, '-all');
    if ischar(w), w = {w}; end
    tab{end + 1} = struct('list', m.list, 'pos', m.pos, 'fn', m.fn, 'arm', m.arm, 'which_all', {cellfun(@(s) g3_record('path', s, ctx), w(:)', 'UniformOutput', false)}); %#ok<AGROW>
end
rec.notes.menu = tab;
g3_record('emit', ctx.out, ctx.outDir, rec);
end

% ------------------------------------------------------------------------------------------------ the helpers of ref_g3.m, unchanged
function capture_originals(D, gvDir, bctDir)
% P2-11 handover duty: handles to the original functions, taken before any wrapper folder is on the path (a handle keeps the file it
% resolved to). The 22 arm E wrapper names are those of P2-11 section 1.4. E1 point 3 (P2-11 v0.2d section 4.2): the capture covers 35 names, and
% before any wrapper folder is on the path every handle is checked: functions(handle).file is non-empty and not under the harness's drivers/
% folder. One stop (g3:capture:unbound) names every name that fails, with its file when it has one. A handle made from a name that
% resolves to no file is not a capture.
global P210O
names = {'degrees_dir', 'strengths_dir', 'get_components', 'charpath_B', 'charpath_B_ecc', 'charpath_B_radius', 'charpath_B_diameter', ...
    'nodalpath_bin', 'matching_ind_Min', 'matching_ind_Mout', 'matching_ind_Mall', 'rich_club_bu2', 'rich_club_bd2', ...
    'cost_efficiency_relative_bin', 'charpath_W', 'nodalpath_wei', 'charpath_W_ecc', 'charpath_W_radius', 'charpath_W_diameter', ...
    'rich_club_wu2', 'rich_club_wd2', 'cost_efficiency_relative_wei', 'small_world_propensity', 'community_louvain', ...
    'randmio_und', 'modularity_louvain_und', 'modularity_louvain_QOut_und', 'modularity_louvain_und_sign', ...
    'modularity_louvain_QOut_und_sign', 'modularity_finetune_und_sign', 'modularity_finetune_QOut_und_sign', 'hneg_Louvain', ...
    'hpos_Louvain', 'hneg_Newman', 'hpos_Newman'};
P210O = struct();
for k = 1:numel(names)
    P210O.(names{k}) = str2func(names{k});
end
drv = norm_dir(fileparts(D.g3));
bad = {};
for k = 1:numel(names)
    f = '';
    try
        s = functions(P210O.(names{k}));
        if isfield(s, 'file') && ischar(s.file), f = s.file; end
    catch
        f = '';
    end
    if isempty(f)
        bad{end + 1} = sprintf('%s (no file)', names{k}); %#ok<AGROW>
    elseif strncmp(f, [drv filesep], numel(drv) + 1)
        bad{end + 1} = sprintf('%s (file %s is under drivers/)', names{k}, clean_gv(f, gvDir, bctDir, D.g3)); %#ok<AGROW>
    end
end
if ~isempty(bad)
    error('g3:capture:unbound', 'E1 point 3: %d of %d captured names do not resolve to a GraphVar or BCT file: %s', numel(bad), numel(names), ...
        strjoin(bad, '; '));
end
end

function check_swp_file(gvDir, bctDir, here)
% E1 point 2 (P2-11 v0.2d section 4.2): right after the folder is added, which of small_world_propensity must give exactly the file in
% ext/Network Community Toolbox; otherwise the stop g3:path:swp_file is raised with the file found (none is said as "no file").
want = fullfile(gvDir, 'src', 'ext', 'Network Community Toolbox', 'small_world_propensity.m');
got = which('small_world_propensity');
if ~same_file(got, want)
    g3 = fullfile(here, 'g3');
    error('g3:path:swp_file', 'E1 point 2: which small_world_propensity gives %s, expected %s', no_file(clean_gv(got, gvDir, bctDir, g3)), ...
        clean_gv(want, gvDir, bctDir, g3));
end
end

function check_swp_order(D, gvDir, bctDir)
% E1 point 4 (P2-11 v0.2d section 4.2): after the wrapper folders are added and rehash, which -all of small_world_propensity lists the seeding
% wrapper (the file in g3/wrapG) first, GraphVar's file second, and no other entry. The stop g3:path:swp_order names the list found.
want = {fullfile(D.g3wrapG, 'small_world_propensity.m'), fullfile(gvDir, 'src', 'ext', 'Network Community Toolbox', 'small_world_propensity.m')};
got = which('small_world_propensity', '-all');
if ischar(got), got = {got}; end
got = got(:)';
ok = numel(got) == 2;
for k = 1:min(numel(got), 2)
    ok = ok && same_file(got{k}, want{k});
end
if ~ok
    cl = cellfun(@(s) clean_gv(s, gvDir, bctDir, D.g3), got, 'UniformOutput', false);
    error('g3:path:swp_order', 'E1 point 4: which -all small_world_propensity lists %d entries [%s]; expected the seeding wrapper %s first, then GraphVar''s %s, and nothing else', ...
        numel(got), strjoin(cl, '; '), clean_gv(want{1}, gvDir, bctDir, D.g3), clean_gv(want{2}, gvDir, bctDir, D.g3));
end
end

function tf = same_file(a, b)
% which -all may append a note after a shadowed entry; only the leading path counts
tf = false;
if ~ischar(a) || isempty(a), return; end
a = regexprep(a, '\s+%.*$', '');
tf = strcmp(a, b);
end

function s = norm_dir(s)
while numel(s) > 1 && (s(end) == '/' || s(end) == '\')
    s = s(1:end - 1);
end
end

function s = no_file(s)
if isempty(s), s = 'no file'; end
end

function p = clean_gv(p, gvDir, bctDir, g3Dir)
% the form of part_env's clean_path (<GV>, <BCT>, <DRV>, <MATLABROOT>), so no runner path is in an error message or a record
if isempty(p), return; end
p = strrep(p, norm_dir(gvDir), '<GV>');
p = strrep(p, norm_dir(bctDir), '<BCT>');
p = strrep(p, fileparts(g3Dir), '<DRV>');
p = strrep(p, matlabroot, '<MATLABROOT>');
end

function job = find_job(q, id)
for k = 1:numel(q.jobs)
    if strcmp(q.jobs{k}.id, id), job = q.jobs{k}; return; end
end
error('g3:part:job', 'part lists job %s, which the kit does not have', id);
end

function q = normalise_kit(q)
% jsondecode gives a struct array for a homogeneous list of objects and a cell for another; the driver works on cells (and a struct array
% for the menu). Every list field named by P2-11 section 3.2 to section 3.4 is made a cell of strings, a row of numbers or a cell of structs.
q.menu = menu_table(rows(q.menu));
sn = fieldnames(q.sets);
for k = 1:numel(sn)
    q.sets.(sn{k}).subjects = rows(q.sets.(sn{k}).subjects);
end
J = rows(q.jobs);
for k = 1:numel(J)
    j = J{k};
    j.thresholds = strs(j.thresholds);
    j.subjects = double(j.subjects(:)');
    j.items.binary = rows(j.items.binary);
    j.items.weighted = rows(j.items.weighted);
    j.exclusions = strs(j.exclusions);
    if isempty(j.mask), j.mask = []; end
    if isempty(j.dynamic), j.dynamic = []; end
    J{k} = j;
end
q.jobs = J;
P = rows(q.parts);
for k = 1:numel(P)
    P{k}.jobs = strs(P{k}.jobs);
    if isfield(P{k}, 'calls'), P{k}.calls = strs(P{k}.calls); end
end
q.parts = P;
if isfield(q, 'fn_calls'), q.fn_calls = rows(q.fn_calls); end
end

function c = rows(x)
% a list of objects as a cell column of structs ({} for an empty list)
if isempty(x), c = {}; elseif iscell(x), c = x(:); else, c = num2cell(x(:)); end
end

function c = strs(x)
% a list of strings as a cell row of char ({} for an empty list; a single string is a one-element list)
if isempty(x), c = {}; elseif ischar(x), c = {x}; else, c = cellstr(x(:))'; end
end

function m = menu_table(r)
m = struct('list', {}, 'pos', {}, 'id', {}, 'fn', {}, 'arm', {}, 'cls', {});
for k = 1:numel(r)
    x = r{k};
    m(end + 1) = struct('list', x.list, 'pos', double(x.pos), 'id', x.id, 'fn', x.fn, 'arm', x.arm, 'cls', x.cls); %#ok<AGROW>
end
end
