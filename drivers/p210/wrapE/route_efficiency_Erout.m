function varargout = route_efficiency_Erout(varargin)
% P2-10 battery, E arm: the engine's function for I7 to I9, DEVIATIONS 48 (the menu name is undefined in GraphVar;
% the engine computes what GraphVar's helper rout_efficiency_Erout computes). No draws, so no reseed.
% G3 battery (P2-11 section 0, K8 class (d), and section 3.6 item 4): only when the G3 driver is running (global G3LV is a struct), the
% call that CalcVars makes leaves one item-e entry under this name (g3_guard: the guard, then the log), so that I7 to I9 have the
% evidence that K8 asks for. The P2-10 battery never sets G3LV, so its log is unchanged.
global G3LV
g3 = isstruct(G3LV) && g3_guard('route_efficiency_Erout');
[varargout{1:max(nargout, 1)}] = rout_efficiency_Erout(varargin{:});
if g3
    g3_guard('route_efficiency_Erout', varargin{1}, varargout{1}, isempty(varargin{1}));
end
end
