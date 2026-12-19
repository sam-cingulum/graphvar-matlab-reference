function varargout = degrees_und(varargin)
% Negative-zero battery: same-name recording wrapper. CalcVars calls the menu item by name; this logs the matrix the item receives (every word,
% so the sign of every zero) and then calls the original through the handle captured before this folder went on the path. It changes nothing.
global NZ
W = varargin{1};
NZ.calls = NZ.calls + 1;
NZ.log{end+1} = struct('k', NZ.calls, 'name', 'degrees_und', 'sz', size(W), 'cls', class(W), 'words', {nz_words(W)});
[varargout{1:max(nargout, 1)}] = NZ.orig.degrees_und(varargin{:});
end
