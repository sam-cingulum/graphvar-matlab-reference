function varargout = modularity_finetune_QOut_und_sign(varargin)
% P2-10 battery, G arm: same-name seeding wrapper: reseeds, then calls the original through its captured handle
[varargout{1:max(nargout, 1)}] = p210_call('modularity_finetune_QOut_und_sign', 'meas', p210_orig('modularity_finetune_QOut_und_sign'), nargout, varargin{:});
end
