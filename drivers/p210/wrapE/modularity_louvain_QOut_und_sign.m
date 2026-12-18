function varargout = modularity_louvain_QOut_und_sign(varargin)
% P2-10 battery, E arm: the engine's function for C7, DEVIATIONS 51: the mean of 100 Q values of the signed sibling
[varargout{1:max(nargout, 1)}] = p210_call('modularity_louvain_QOut_und_sign', 'meas', @p210_core_c7, nargout, varargin{:});
end
