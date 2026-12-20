function varargout = p208_call(name, kind, fh, nout, varargin)
% P2-08 battery. The one place where the stream is set. Called by a same-name wrapper (drivers/p208/wrap, wrapN) in place of a function
% that GraphVar's group job or its permutation test calls by name. The seed rule is the engine's (P2-05 sections 5.1 and 5.2,
% DEVIATIONS 31; the numbering of the group steps is P2-08 section 8):
%   kind 'net'    (a null model): seed = mod(J + k  - 1, 2^32), k  counts the null-model calls of the job
%   kind 'meas'   (an evaluation that draws): seed = mod(J + 2^31 + k' - 1, 2^32), k' counts the outermost evaluations that draw
%   kind 'unit'   (the start of one permutation of the permutation test): a 'meas' evaluation that stays open until the driver closes it,
%                 so that the calls after it in the same permutation share its stream (P2-08 section 8.3)
%   kind 'nodraw' (an evaluation that is expected not to draw): no seed, no count; the stream position before and after is logged
% A call made inside another seeded call, or inside an open unit, is passed through (one evaluation, one seed). A call on an empty
% first argument is passed through unseeded and uncounted. Each call is logged: kind, name, k, seed, the first input's size, the stream
% position before (only 'nodraw') and after = the next four rand values, taken right after the call with the state restored.
global P208
n = max(nout, 1);
a1 = varargin{1};
if P208.depth > 0
    [varargout{1:n}] = fh(varargin{:});
    return
end
if strcmp(kind, 'unit')
    P208.unit = 0;      % the call that starts a permutation closes the previous one
end
if P208.unit > 0
    try
        [varargout{1:n}] = fh(varargin{:});
    catch err
        P208.log{end+1} = mk(name, 'in', 0, -1, a1, [], [], [err.identifier ' | ' err.message]);
        rethrow(err);
    end
    P208.log{end+1} = mk(name, 'in', 0, -1, a1, [], peek(), '');
    return
end
if isempty(a1) && ~strcmp(kind, 'nodraw')
    try
        [varargout{1:n}] = fh(varargin{:});
    catch err
        P208.log{end+1} = mk(name, 'empty', 0, -1, a1, [], [], [err.identifier ' | ' err.message]);
        rethrow(err);
    end
    P208.log{end+1} = mk(name, 'empty', 0, -1, a1, [], [], '');
    return
end
before = [];
k = 0;
seed = -1;
if strcmp(kind, 'nodraw')
    before = peek();
elseif strcmp(kind, 'net')
    P208.kNet = P208.kNet + 1;
    k = P208.kNet;
    seed = mod(P208.J + k - 1, 2^32);
    rng(seed, 'twister');
else
    P208.kMeas = P208.kMeas + 1;
    k = P208.kMeas;
    seed = mod(P208.J + 2^31 + k - 1, 2^32);
    rng(seed, 'twister');
end
P208.depth = 1;
try
    [varargout{1:n}] = fh(varargin{:});
catch err
    P208.depth = 0;
    P208.log{end+1} = mk(name, kind, k, seed, a1, before, [], [err.identifier ' | ' err.message]);
    rethrow(err);
end
P208.depth = 0;
P208.log{end+1} = mk(name, kind, k, seed, a1, before, peek(), '');
if strcmp(kind, 'unit')
    P208.unit = 1;
end
end

function a = peek()
s = rng;
a = rand(1, 4);
rng(s);
end

function e = mk(name, kind, k, seed, a1, before, after, errtxt)
e = struct('kind', kind, 'name', name, 'k', k, 'seed', seed, 'sz', size(a1), 'before', [], 'after', [], 'err', errtxt);
if ~isempty(before), e.before = cellstr(num2hex(before))'; end
if ~isempty(after), e.after = cellstr(num2hex(after))'; end
end
