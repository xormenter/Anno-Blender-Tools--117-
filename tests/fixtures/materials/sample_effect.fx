// self-written effect
#include "../include/a.fxh"
MaterialRef CutOutSample;

/* MaterialRef Commented; */
MaterialRef SampleCommon[
	ENABLE_NORMAL_PARAMS,
#if SOMETHING
	ENABLE_EXTRA_PARAMS,
#endif
	ENABLE_OTHER // trailing
];
MaterialRef Missing;
