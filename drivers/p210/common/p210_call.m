function varargout = p210_call(name, kind, fh, nout, varargin)
% P2-10 battery. The one place where the job's stream is set. Called by a same-name wrapper (wrapG, wrapE) in place of a GraphVar or
% BCT function that CalcVars calls by name. The seed rule is the engine's (P2-05 section 5, DEVIATIONS 31):
%   kind 'net'  (a randomiser): seed_k  = mod(J + k  - 1, 2^32), k  counts the randomiser calls in the job
%   kind 'meas' (a drawing menu item): seed_k' = mod(J + 2^31 + k' - 1, 2^32), k' counts the outermost calls of drawing items
% A call made while another wrapped call is running (depth above 0) is passed through: one evaluation, one seed. A call on an empty
% input is passed through unseeded and uncounted (the engine evaluates no measure on an empty graph) and logged with kind 'empty'.
% Each seeded call is logged: kind, name, k, seed, the input's digest and size, the first output's digest, and after = rand(1, 4)
% taken from the stream right after the call, with the state restored so the call that follows sees the same state.
global P210 G3LV
n = max(nout, 1);
W = varargin{1};
if P210.depth > 0
    [varargout{1:n}] = fh(varargin{:});
    return
end
if isempty(W)
    e = struct('kind', 'empty', 'name', name, 'k', 0, 'seed', -1, 'sz', size(W), 'dig', p210_dig(W), 'odig', [], 'after', [], 'err', '');
    try
        [varargout{1:n}] = fh(varargin{:});
    catch err
        e.err = [err.identifier ' | ' err.message];
        P210.log{end+1} = e;
        rethrow(err);
    end
    P210.log{end+1} = e;
    return
end
if strcmp(kind, 'net')
    P210.kNet = P210.kNet + 1;
    k = P210.kNet;
    seed = mod(P210.J + k - 1, 2^32);
else
    P210.kMeas = P210.kMeas + 1;
    k = P210.kMeas;
    seed = mod(P210.J + 2^31 + k - 1, 2^32);
end
e = struct('kind', kind, 'name', name, 'k', k, 'seed', seed, 'sz', size(W), 'dig', p210_dig(W), 'odig', [], 'after', [], 'err', '');
lv0 = g3_lv(G3LV);
rng(seed, 'twister');
P210.depth = 1;
try
    [varargout{1:n}] = fh(varargin{:});
catch err
    P210.depth = 0;
    e.err = [err.identifier ' | ' err.message];
    if ~isempty(lv0), e.lv = g3_lv(G3LV) - lv0; e.fn = func2str(fh); end
    P210.log{end+1} = e;
    rethrow(err);
end
P210.depth = 0;
s = rng;
e.after = rand(1, 4);
rng(s);
if isnumeric(varargout{1}), e.odig = p210_dig(varargout{1}); end
if ~isempty(lv0), e.lv = g3_lv(G3LV) - lv0; e.fn = func2str(fh); end
P210.log{end+1} = e;
end

function v = g3_lv(L)
% G3 battery (P2-11 section 3.6 item 3): [signed pass pass3] of the signed Louvain wrapper's branch counters (global G3LV, set by the
% G3 driver); [] when there is none (the P2-10 battery), so that the P2-10 log is unchanged. A seeded entry then carries lv = the difference
% over the evaluation, and fn = func2str of the function it called (K8 classes (b) and (c), P2-11 section 0: the p210_core_* name for
% C2, C7, C9, C10 and C11).
v = [];
if isstruct(L) && isfield(L, 'signed'), v = [L.signed L.pass L.pass3]; end
end
