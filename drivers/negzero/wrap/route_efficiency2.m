function varargout = route_efficiency2(varargin)
% Negative-zero battery, as P2-10 arm E: the menu name is undefined in GraphVar (DEVIATIONS 48), so the item runs GraphVar's helper
% rout_efficiency2. This wrapper logs the matrix the item receives (every word), then calls the helper. It changes nothing.
global NZ
W = varargin{1};
NZ.calls = NZ.calls + 1;
NZ.log{end+1} = struct('k', NZ.calls, 'name', 'route_efficiency2', 'sz', size(W), 'cls', class(W), 'words', {nz_words(W)});
[varargout{1:max(nargout, 1)}] = rout_efficiency2(varargin{:});
end
