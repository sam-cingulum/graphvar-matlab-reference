function varargout = route_efficiency_Erout(varargin)
% P2-10 battery, E arm: the engine's function for I7 to I9, DEVIATIONS 48 (the menu name is undefined in GraphVar;
% the engine computes what GraphVar's helper rout_efficiency_Erout computes). No draws, so no reseed.
[varargout{1:max(nargout, 1)}] = rout_efficiency_Erout(varargin{:});
end
