function varargout = hpos_Louvain(varargin)
% P2-10 battery, E arm: the engine's function for C11, DEVIATIONS 40: gamma 1 supplied
[varargout{1:max(nargout, 1)}] = p210_call('hpos_Louvain', 'meas', @p210_core_c11, nargout, varargin{:});
end
