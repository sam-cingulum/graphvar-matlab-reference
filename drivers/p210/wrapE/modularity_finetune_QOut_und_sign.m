function varargout = modularity_finetune_QOut_und_sign(varargin)
% P2-10 battery, E arm: the engine's function for C9, DEVIATIONS 50: the mean of 100 Q values computed from the partition
[varargout{1:max(nargout, 1)}] = p210_call('modularity_finetune_QOut_und_sign', 'meas', @p210_core_c9, nargout, varargin{:});
end
