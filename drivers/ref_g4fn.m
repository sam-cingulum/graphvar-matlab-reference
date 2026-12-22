function ref_g4fn(bctDir, gvDir, kitDir, outDir, part, role)
% G4 battery, part 1 (P2-12): the direct calls of lanes 1M and 1R. One record per call, in the order of the kit.
% Written only from P2-12 sections 1 to 5 and 7, P1-01 section 4 (v4) and P2-05 section 3.4, not from any toolbox file. It calls the function
% that the kit names, checks first that the name resolves to the expected file, and stores what comes back.
% Kit: kitDir/g4fn.json and the binary64 words of its matrices, kitDir/g4fn.bin (big-endian, column-major).
%   mats   list of {name, size [r c], off}          off: number of words in front of the matrix
%   calls  list of {id, part, op, fn, from, args, outs, seed, needs}
%     args   list of {name, kind, value}            kinds: see arg_value. name is the field of a refusal's input, '' elsewhere
%     outs   names of the outputs to ask for        seed: a number for a function that draws, else null
%     from   bct, gv, arme, rules, g4 or matlab     needs: list of {fn, from}, further functions that the call reaches
%            or bundled: GraphVar's own copy of BCT, in front of BCT 2019 for this one call (line 45, recorded beside arm G)
%   op  fn         outs = fn(args)                  op  prim       fn is cube, gram, tmul or eig
%       rule       g3_rules(fn, handle, W)              construct  P1-01 section 4 with BCT's own threshold functions;
%                                                                  args R, keep, type, value, mode, rule, and P for type significance
%       refuse     g4_refuse(fn, fields)                threshold  g4_threshold(texts, type)
%       typed      str2double on a cell of texts, and on each text (line 10)
% Writes outDir/g4fn_<part>.jsonl: a begin line and a record per call, or for part env one record with every path. Seconds go to the timing
% file only, when role is given. An error of the called function is a result and goes into the record. An error of the kit or of the path
% stops the part.
% A result that isreal calls not real is stored as <name>_re and <name>_im, never under its own name, and notes.complex lists the name.
% Which files MATLAB has loaded goes to results/session/reached/ (one text file per part), never into a record: it can differ from draw to draw.
if nargin < 6, role = ''; end
here = fileparts(mfilename('fullpath'));
gvs = fullfile(gvDir, 'src');
warning('off', 'backtrace');
warning('off', 'MATLAB:dispatcher:nameConflict');
% the path of P2-10 section 1.2: GraphVar's folders, BCT 2019-03-03 in front of them, GraphVar's bundled BCT behind; then the harness's
addpath(fullfile(gvs, 'gui', 'helper'), fullfile(gvs, 'calc'), fullfile(gvs, 'gui'), gvs);
addpath(bctDir);
addpath(fullfile(gvs, 'ext', 'BCT'), '-end');
addpath(fullfile(gvs, 'ext', 'Network Community Toolbox'), '-end');
addpath(fullfile(here, 'g3'), fullfile(here, 'g3', 'common'), fullfile(here, 'g4'), fullfile(here, 'g4', 'arme'));
if ~isfolder(outDir), mkdir(outDir); end
out = fullfile(outDir, ['g4fn_' part '.jsonl']);
if isfile(out), delete(out); end
g3_record('blobs_reset');
q = jsondecode(fileread(fullfile(kitDir, 'g4fn.json')));
ctx = struct('bct', bctDir, 'gv', gvDir, 'copy', fullfile(gvs, 'ext', 'BCT'), 'D', struct('g3', fullfile(here, 'g3')), 'X', read_words(fullfile(kitDir, 'g4fn.bin')));
ctx.mats = rows(q.mats);
ctx.names = cell(1, numel(ctx.mats));
for k = 1:numel(ctx.mats), ctx.names{k} = ctx.mats{k}.name; end
calls = rows(q.calls);
if strcmp(part, 'env')
    env_part(calls, out, outDir, ctx);
    return
end
count = 0;
for k = 1:numel(calls)
    c = calls{k};
    if ~strcmp(c.part, part), continue, end
    count = count + 1;
    if strcmp(c.fn, 'small_world_propensity') || strcmp(c.fn, 'small_world_propensity_bin'), stand_in(here, outDir); end
    bundled_first(strcmp(c.from, 'bundled'), ctx);
    [places, wrong] = resolve({c}, ctx);
    if ~isempty(wrong), error('g4fn:path', 'call %s: %s', c.id, wrong); end
    args = arg_list(c, ctx);
    never_start(c, args);
    g3_record('emit', out, outDir, g3_record('new', [c.id '-begin'], 'begin'));
    rec = g3_record('new', c.id, part);
    rec.notes.op = c.op;
    rec.notes.fn = c.fn;
    rec.notes.which = places;
    lastwarn('');
    t0 = tic;
    try
        rec.outputs = run_call(c, args, rec.outputs);
    catch err
        rec.error = g3_record('errs', err);
    end
    seconds = toc(t0);
    if strcmp(c.op, 'fn') && ~isempty(c.seed), rec.outputs.after = rand(1, 4); end      % the next draws, also after an error (line 66)
    rec = split_complex(rec);
    [msg, id] = lastwarn;
    if ~isempty(msg), rec.notes.warning = struct('identifier', id, 'message', msg); end
    g3_record('emit', out, outDir, rec);
    if ~isempty(role), g3_record('timing', role, ['g4fn_' part], c.id, seconds); end
end
if count == 0, error('g4fn:part', 'the kit has no call in part %s', part); end
reached_files(part, role, ctx);
end

% ------------------------------------------------------------------------------------------------ the calls
function o = run_call(c, args, o)
switch c.op
    case 'fn'
        names = rows(c.outs);
        r = cell(1, numel(names));
        if ~isempty(c.seed), rng(c.seed, 'twister'); end
        [r{:}] = feval(c.fn, args{:});
        for k = 1:numel(names), o.(names{k}) = r{k}; end
    case 'rule'
        o.out = g3_rules(c.fn, str2func(c.fn), args{1});
    case 'prim'
        o = primitive(c.fn, args, o);
    case 'construct'
        o.W = construct(args{:});
    case 'refuse'
        s = struct();
        list = rows(c.args);
        for k = 1:numel(list), s.(list{k}.name) = args{k}; end
        g4_refuse(c.fn, s);
        o.passed = 1;
    case 'threshold'
        o.value = g4_threshold(args{1}, args{2});
    case 'typed'
        o = typed(args{1}, o);
    otherwise
        error('g4fn:op', 'no operation named %s', c.op);
end
end

function o = typed(texts, o)
% P2-12 line 10: a user's threshold texts become numbers by one call on the cell of all of them; single is one call per text, which must give
% the same words
o.value = str2double(texts);
one = zeros(1, numel(texts));                                               % a text such as 1i makes both complex
for k = 1:numel(texts), one(k) = str2double(texts{k}); end
o.single = one;
o.same = isreal(o.value) == isreal(one) && isequal(num2hex(real(o.value(:))), num2hex(real(one(:)))) ...
    && isequal(num2hex(imag(o.value(:))), num2hex(imag(one(:))));
end

function rec = split_complex(rec)
% The record writer keeps the real part only, without an error, when an array has more than 4,096 words. So the parts are stored apart, also
% when the imaginary part is all zero: what isreal says is what counts.
names = fieldnames(rec.outputs);
o = struct();
list = cell(1, 0);
for k = 1:numel(names)
    v = rec.outputs.(names{k});
    if isreal(v)
        o.(names{k}) = v;
    else
        o.([names{k} '_re']) = real(v);
        o.([names{k} '_im']) = imag(v);
        list{end + 1} = names{k}; %#ok<AGROW>
    end
end
rec.outputs = o;
if ~isempty(list), rec.notes.complex = list; end
end

function o = primitive(name, args, o)
% P2-12 lines 76, 78 and 79: MATLAB's own operation, written the way the measures write it
A = args{1};
switch name
    case 'cube'
        o.P = A^3;
    case 'gram'
        o.G = A.' * A;
    case 'tmul'
        B = args{2};
        o.C = A.' * B;
    case 'eig'
        [V, D] = eig(A);
        o.V = V;
        o.D = D;
    otherwise
        error('g4fn:prim', 'no primitive named %s', name);
end
end

function W = construct(R, keep, type, value, mode, rule, P)
% P1-01 section 4, v4, steps A to C: no zero is rewritten on the way in, so a -0 stays unless a step sets the entry. value is the number, not
% its text (line 10 has the texts). keep is one flag per region, or 0 x 0 for all regions. P, the p-values, comes with type significance only
% and is masked like R; an entry with P equal to value stays.
if strcmp(type, 'significance') ~= (nargin > 6)
    error('g4fn:construct:args', 'construct takes P for type significance, and only then');
end
if ~isempty(keep)
    keep = keep ~= 0;
    R = R(keep, keep);
    if nargin > 6, P = P(keep, keep); end
end
n = size(R, 1);
switch type
    case 'none'
        W = R;
        W(1:n + 1:end) = 0;
    case 'absolute'
        W = threshold_absolute(R, value);
    case 'proportional'
        W = threshold_proportional(R, value);
    case 'significance'
        W = R;
        W(P > value) = 0;
        W(1:n + 1:end) = 0;
    otherwise
        error('g4fn:construct:type', 'no threshold type named %s', type);
end
switch [mode ' ' rule]
    case 'binary '
        W(W ~= 0) = 1;
    case 'weighted keep'
        % no word changes
    case 'weighted absolute'
        W = abs(W);
    case 'weighted zero'
        W(W < 0) = 0;
    otherwise
        error('g4fn:construct:mode', 'no mode named %s %s', mode, rule);
end
end

% ------------------------------------------------------------------------------------------------ inputs
function a = arg_list(c, ctx)
list = rows(c.args);
a = cell(1, numel(list));
for k = 1:numel(list), a{k} = arg_value(list{k}, ctx); end
end

function v = arg_value(a, ctx)
switch a.kind
    case 'mat'                                     % a matrix of the kit
        v = matrix(a.value, ctx);
    case 'columns'                                 % its columns as a p x 1 cell, the form GraphVar hands to agreement
        M = matrix(a.value, ctx);
        v = cell(size(M, 2), 1);
        for k = 1:size(M, 2), v{k} = M(:, k); end
    case 'distances'                               % the hop distances of a matrix, from body E1 (line 29)
        v = g4e_dist_bin(matrix(a.value, ctx));
    case 'number'                                  % 16 hex digits
        v = hex2num(a.value);
    case 'flag'
        v = a.value ~= 0;
    case 'text'
        v = a.value;
        if isempty(v), v = ''; end
    case 'texts'
        v = rows(a.value);
    otherwise
        error('g4fn:arg', 'no argument kind named %s', a.kind);
end
end

function M = matrix(name, ctx)
k = find(strcmp(name, ctx.names));
if numel(k) ~= 1, error('g4fn:matrix', 'the kit has %d matrices named %s', numel(k), name); end
m = ctx.mats{k};
count = m.size(1) * m.size(2);
if m.off < 0 || m.off + count > numel(ctx.X), error('g4fn:matrix', 'matrix %s lies outside the word file', name); end
M = reshape(ctx.X(m.off + 1:m.off + count), m.size(1), m.size(2));
end

function X = read_words(f)
fid = fopen(f, 'r', 'ieee-be');
if fid < 0, error('g4fn:open', 'cannot open the word file of the kit'); end
u = fread(fid, Inf, '*uint64');
fclose(fid);
X = typecast(u(:), 'double');
end

function c = rows(x)
% a JSON list as a 1 x n cell (jsondecode gives a struct array, a cell or [] for it)
if iscell(x)
    c = reshape(x, 1, numel(x));
elseif isempty(x)
    c = cell(1, 0);
else
    c = num2cell(reshape(x, 1, numel(x)));
end
end

% ------------------------------------------------------------------------------------------------ the path
function [places, wrong] = resolve(calls, ctx)
% Where every function of these calls resolves, runner folders replaced; wrong is '' or the first name that is not where the kit says.
places = cell(1, 0);
wrong = '';
for k = 1:numel(calls)
    c = calls{k};
    need = [{struct('fn', c.fn, 'from', c.from)}, rows(c.needs)];
    for j = 1:numel(need)
        fn = need{j}.fn;
        from = need{j}.from;
        if any(strcmp(c.op, {'prim', 'construct', 'refuse', 'threshold'})) && j == 1, continue, end      % fn is no function name
        p = g3_record('path', which(fn), ctx);
        entry = [fn ' ' p];
        if ~any(strcmp(entry, places)), places{end + 1} = entry; end %#ok<AGROW>
        switch from
            case 'bct', ok = strcmp(p, ['<BCT>/' fn '.m']);
            case 'gv', ok = startsWith(p, '<GV>/') && endsWith(p, ['/' fn '.m']);
            case 'bundled', ok = strcmp(p, ['<GV>/src/ext/BCT/' fn '.m']);
            case 'arme', ok = strcmp(p, ['<DRV>/g4/arme/' fn '.m']);
            case 'g4', ok = strcmp(p, ['<DRV>/g4/' fn '.m']);
            case 'rules', ok = strcmp(p, ['<DRV>/g3/common/' fn '.m']);
            case 'matlab', ok = startsWith(p, 'built-in') || startsWith(p, '<MATLABROOT>/');
            otherwise, error('g4fn:from', 'no place named %s', from);
        end
        if ~ok && isempty(wrong), wrong = sprintf('%s is not in %s but resolves to "%s"', fn, from, p); end
    end
end
end

function bundled_first(yes, ctx)
% addpath moves a folder that is on the path already
if yes, addpath(ctx.copy); else, addpath(ctx.copy, '-end'); end
end

function env_part(calls, out, outDir, ctx)
% P2-12 section 2: the full path of every function that is compared, before anything runs. The record is written, then a wrong path stops.
here = fileparts(ctx.D.g3);
stand_in(here, outDir);
rec = g3_record('new', 'g4fn-env', 'env');
rec.notes.version = version;
rec.notes.blas = version('-blas');
rec.notes.lapack = version('-lapack');
places = cell(1, 0);
wrong = '';
for k = 1:numel(calls)
    bundled_first(strcmp(calls{k}.from, 'bundled'), ctx);
    [p, w] = resolve(calls(k), ctx);
    places = [places, p]; %#ok<AGROW>
    if isempty(wrong), wrong = w; end
end
rec.notes.which = unique(places);
rec.notes.wrong = wrong;
own = numel(dir(fullfile(ctx.gv, '**', 'str2double.m')));                     % line 10 calls MATLAB's; GraphVar must not bring one of its own
rec.outputs.own_str2double = own;
rec.outputs.calls = numel(calls);
rec.outputs.threads = maxNumCompThreads;
g3_record('emit', out, outDir, rec);
if ~isempty(wrong), error('g4fn:path', '%s', wrong); end
if own > 0, error('g4fn:path', 'GraphVar brings a str2double of its own'); end
end

function reached_files(part, role, ctx)
% Every file of BCT, GraphVar and this harness that MATLAB has loaded since the session began (not only by the last call), and how many others.
% The folder is neither hashed nor compared nor scored, like the one of the timing file.
[m, x] = inmem('-completenames');
f = [reshape(m, 1, numel(m)), reshape(x, 1, numel(x))];
ours = cell(1, 0);
other = 0;
for k = 1:numel(f)
    p = g3_record('path', f{k}, ctx);
    if startsWith(p, '<BCT>/') || startsWith(p, '<GV>/') || startsWith(p, '<DRV>/')
        ours{end + 1} = p; %#ok<AGROW>
    else
        other = other + 1;
    end
end
ours = unique(ours);
d = fullfile('results', 'session', 'reached');
if ~isfolder(d), mkdir(d); end
name = ['g4fn_' part '.txt'];
if ~isempty(role), name = [role '_' name]; end
fid = fopen(fullfile(d, name), 'w');
if fid < 0, error('g4fn:open', 'cannot write the list of reached files'); end
fprintf(fid, '# part %s: every file under BCT, GraphVar and drivers that MATLAB has loaded since this session began\n', part);
for k = 1:numel(ours), fprintf(fid, '%s\n', ours{k}); end
fprintf(fid, '# other files: %d\n', other);
fclose(fid);
end

function stand_in(here, outDir)
% Line 75 (P2-05 section 3.4, DEVIATIONS row 33): graphallshortestpaths does not exist on R2026b. The stand-in of the G3 battery is copied to a
% folder of its own, because its neighbours in g3/wrapE would hide functions that are called here.
d = getenv('RUNNER_TEMP');
if isempty(d), d = outDir; end
d = fullfile(d, 'g4standin');
if ~isfolder(d), mkdir(d); end
copyfile(fullfile(here, 'g3', 'wrapE', 'graphallshortestpaths.m'), fullfile(d, 'graphallshortestpaths.m'));
addpath(d);
rehash;
end

% ------------------------------------------------------------------------------------------------ calls that would not return
function never_start(c, args)
% P2-12 section 7: these calls loop for ever or for very long. A kit that asks for one is wrong, so the part stops before the call.
if ~strcmp(c.op, 'fn') || isempty(args), return, end
W = args{1};
bad = '';
switch c.fn
    case 'modularity_louvain_und_sign'
        if ~isequal(W, W.'), bad = 'the matrix is not symmetric'; end
    case 'modularity_finetune_und_sign'
        if ~isequal(W, W.') && size(W, 1) > 20, bad = 'the matrix is not symmetric and has more than 20 nodes'; end
    case {'participation_coef', 'module_degree_zscore'}
        if any(args{2}(:) > 10 * size(W, 1)), bad = 'a label is above ten times the number of nodes'; end
    case {'randmio_und', 'randmio_und_connected', 'randmio_dir', 'randmio_dir_connected'}
        s = struct('W', W, 'directed', any(strcmp(c.fn, {'randmio_dir', 'randmio_dir_connected'})), 'iter', args{2}, 'network', 'the network', ...
            'fn', c.fn);
        try
            g4_refuse('noswap', s);
        catch err
            bad = err.message;
        end
    case 'betweenness_bin'
        D = g4e_dist_bin(W);
        if any(D(:) > 100 & D(:) < Inf), bad = 'a distance is above 100'; end
end
if ~isempty(bad), error('g4fn:never', 'call %s: %s must not start: %s', c.id, c.fn, bad); end
end
