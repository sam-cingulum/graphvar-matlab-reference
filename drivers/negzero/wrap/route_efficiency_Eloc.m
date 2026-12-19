function varargout = route_efficiency_Eloc(varargin)
% Negative-zero battery, as P2-10 arm E: runs GraphVar's helper rout_efficiency_Eloc (DEVIATIONS 48) after logging the matrix it receives.
global NZ
W = varargin{1};
NZ.calls = NZ.calls + 1;
NZ.log{end+1} = struct('k', NZ.calls, 'name', 'route_efficiency_Eloc', 'sz', size(W), 'cls', class(W), 'words', {nz_words(W)});
[varargout{1:max(nargout, 1)}] = rout_efficiency_Eloc(varargin{:});
end
