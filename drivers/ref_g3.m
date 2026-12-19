function ref_g3(bctDir, gvDir, kitDir, outDir, part, role)
% G3 battery (R2026b): GraphVar 2.03a's own job path run in batch on the G3 kit (P2-11 v0.2b section 3 and section 6, H2; P2-10 section 1 to
% section 6 and section 8). Follows the spec wording only; the model for the structure is drivers/ref_p210.m (harness code written from spec).
% Inputs: kitDir/jobs.json and the set files it names (P2-11 section 3.1). Writes outDir/g3_<part>.jsonl, one JSON record per line: a begin
% record, then one record per job (P2-11 section 3.6); arrays of more than 4,096 words go to outDir/blobs as big-endian binary64.
% PART is the name of an entry of jobs.json "parts" (P2-11 section 3.2), or 'env' (H7, drivers/g3/part_env.m). ROLE ('clean' or 'probed', optional)
% makes the driver append one timing line per job (g3_record 'timing'; P2-11 section 3.6 item 6).
% What it does, in the order P2-11 section 6 (H2) lists:
%   1. path as P2-10 section 1.2: GraphVar's folders, then BCT 2019-03-03 in front of them, GraphVar's bundled BCT last.
%   2. driver duty (handover of 18 Dec): BEFORE any wrapper folder is on the path, P210O.<name> = str2func(name) for the 22 arm E wrapper names
%      of P2-11 section 1.4, small_world_propensity, community_louvain and the eleven names drivers/p210/wrapE and wrapG keep (P2-10 section 4).
%      Erratum E1 (P2-11 v0.2d, end of section 4.2) adds three things around it. Point 1: after the path of item 1, the one folder
%      ext/Network Community Toolbox of the GraphVar tree is added at the END of the path (not recursively). Point 2: the name
%      small_world_propensity must then resolve (which) to that folder's file, else the stop g3:path:swp_file. Point 3: every captured handle
%      is checked, functions(h).file non-empty and not under drivers/, and one stop g3:capture:unbound names every failing name. Point 4: after
%      the wrapper folders and rehash, which -all of small_world_propensity must list the seeding wrapper (g3/wrapG) first, GraphVar's file
%      second and nothing else, else the stop g3:path:swp_order (not run for part fn, which has no wrapper folder, P2-11 section 3.8 point 1).
%   3. wrapper folders (not for part fn, which calls the menu functions with no wrapper folder on the path, P2-11 section 3.8 point 1): in
%      front order g3/wrapE, p210/wrapE, g3/wrapG, p210/wrapG, g3/stubs, p210/stubs, then the common folders. Arm E and arm G are chosen by
%      the function name alone: no function name is in both arms (P2-11 section 1.5).
%   4. jobs: for each job of the part, in the part's order: g3_job. A job of mode 'engine-only' is skipped (P2-11 section 0, F14).
% No MATLAB command beyond this file is needed to run a part; the gate's release check is the workflow's, not this file's.
if nargin < 6, role = ''; end
gvs = fullfile(gvDir, 'src');
if ~isfolder(outDir), mkdir(outDir); end
g3_record('blobs_reset');   % the blob names written in this part (a name written twice stops the run: g3:record:blob_twice)
out = fullfile(outDir, ['g3_' part '.jsonl']);
if isfile(out), delete(out); end
warning('off', 'backtrace');
warning('off', 'MATLAB:dispatcher:nameConflict');
addpath(fullfile(gvs, 'gui', 'helper'), fullfile(gvs, 'calc'), fullfile(gvs, 'gui'), gvs);
addpath(bctDir);
addpath(fullfile(gvs, 'ext', 'BCT'), '-end');
% E1 point 1 (P2-11 v0.2d section 4.2): GraphVar's own small_world_propensity lives in this one folder; added at the end, like ext/BCT, and not
% as a recursive path (its three file names are shared with no other folder, so no other name resolves differently).
addpath(fullfile(gvs, 'ext', 'Network Community Toolbox'), '-end');
here = fileparts(mfilename('fullpath'));
check_swp_file(gvDir, bctDir, here);   % E1 point 2
D = struct('g3', fullfile(here, 'g3'), 'g3stubs', fullfile(here, 'g3', 'stubs'), 'g3common', fullfile(here, 'g3', 'common'), ...
    'g3wrapE', fullfile(here, 'g3', 'wrapE'), 'g3wrapG', fullfile(here, 'g3', 'wrapG'), 'stubs', fullfile(here, 'p210', 'stubs'), ...
    'common', fullfile(here, 'p210', 'common'), 'wrapE', fullfile(here, 'p210', 'wrapE'), 'wrapG', fullfile(here, 'p210', 'wrapG'));
q = normalise_kit(jsondecode(fileread(fullfile(kitDir, 'jobs.json'))));
tmp = getenv('G3_WORK');
if isempty(tmp), tmp = fullfile(outDir, 'g3work'); end
ctx = struct('q', q, 'menu', q.menu, 'kit', kitDir, 'D', D, 'out', out, 'outDir', outDir, 'tmp', tmp, 'bct', bctDir, 'gv', gvDir, ...
    'part', part, 'role', role);
global P210 P210O G3LV workspacePath running %#ok<NUSED>
P210 = struct('J', 0, 'kNet', 0, 'kMeas', 0, 'depth', 0, 'log', {{}}, 'dlg', {{}}, 'warn', {{}}, 'nwb', 0, 'arm', '', ...
    'guard_passed', 0, 'item_e', struct(), 'item_e_empty', struct());
G3LV = struct('calls', 0, 'signed', 0, 'pass', 0, 'pass3', 0, 'first', '');
capture_originals(D, gvDir, bctDir);   % E1 point 3: checked capture, before any wrapper folder is on the path
addpath(D.g3, D.g3common, D.common, D.g3stubs, D.stubs);   % addpath puts its arguments in front in the order given
if ~strcmp(part, 'fn')
    addpath(D.g3wrapE, D.wrapE, D.g3wrapG, D.wrapG);
end
rehash;
if ~strcmp(part, 'fn'), check_swp_order(D, gvDir, bctDir); end   % E1 point 4
if strcmp(part, 'env')
    if exist('part_env', 'file') ~= 2, error('g3:part:env', 'drivers/g3/part_env.m (H7) is not part of this build'); end
    part_env(ctx);
    return
end
prow = [];
for k = 1:numel(q.parts)
    if strcmp(q.parts{k}.name, part), prow = q.parts{k}; end
end
if isempty(prow), error('g3:part', 'the kit has no part named %s', part); end
if strcmp(prow.family, 'fn')
    g3_fn(ctx, prow);
    return
end
if ~isfolder(tmp), mkdir(tmp); end
for k = 1:numel(prow.jobs)
    job = find_job(q, prow.jobs{k});
    if strcmp(job.mode, 'engine-only'), continue; end
    g3_record('emit', out, outDir, g3_record('new', [job.id '-begin'], 'begin'));
    [rec, secs] = g3_job(ctx, job);
    g3_record('emit', out, outDir, rec);
    if ~isempty(role), g3_record('timing', role, part, job.id, secs); end   % lead ruling E2: time and memory go to the timing file only
end
if isfolder(tmp), rmdir(tmp, 's'); end
end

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
