function varargout = g3_wrap(name, nout, varargin)
% G3 battery (P2-11 section 4.3; H3). Follows the spec wording only. The body every arm E wrapper of section 1.4 shares; the wrapper file
% (wrapE/<name>.m) is one call to this function. Per section 4.3:
%   1 the original is the handle the driver captured before the wrapper folder was added (global P210O.<name>; driver duty);
%   2 guard: acts only when the wrapper's immediate caller is CalcVars (g3_guard); any other caller gets the original's outputs unchanged;
%   3 active: computes the definition of section 1.4 from its input only (g3_rules). It refuses nothing;
%   4 a call on an empty matrix passes through to the original (logged with empty = true);
%   5 draws nothing, takes no k' place; 6 returns the shape of section 1.4's last column (g3_rules); 7 logs per section 3.6 item 4.
global P210O
fh = P210O.(name);
n = max(nout, 1);
if ~g3_guard(name)
    [varargout{1:n}] = fh(varargin{:});
    return
end
if isempty(varargin) || isempty(varargin{1})
    if ~isempty(varargin), g3_guard(name, varargin{1}, [], true); end
    [varargout{1:n}] = fh(varargin{:});
    return
end
W = varargin{1};
out = g3_rules(name, fh, W);
g3_guard(name, W, out, false);
varargout{1} = out;
end
