function varargout = matching_ind_Mout(varargin)
% G3 battery (P2-11 section 1.4, pair B M30, row 16; section 4.3; H3). Same-name arm E wrapper, first on the path in the arm E folder. It acts only
% when its immediate caller is CalcVars and then returns the engine's rule of section 1.4 (g3_rules); any other caller gets the original's
% outputs. The original is the handle the driver captured before this folder was added to the path (global P210O.matching_ind_Mout; driver duty).
[varargout{1:max(nargout, 1)}] = g3_wrap('matching_ind_Mout', nargout, varargin{:});
end
