function varargout = cost_efficiency_relative_wei(varargin)
% G3 battery (P2-11 section 1.4, pair W M51, row 19; section 4.3; H3). Same-name arm E wrapper, first on the path in the arm E folder. It acts only
% when its immediate caller is CalcVars and then returns the engine's rule of section 1.4 (g3_rules); any other caller gets the original's
% outputs. The original is the handle the driver captured before this folder was added to the path (global P210O.cost_efficiency_relative_wei; driver duty).
[varargout{1:max(nargout, 1)}] = g3_wrap('cost_efficiency_relative_wei', nargout, varargin{:});
end
