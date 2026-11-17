
import React from 'react';
import { GameProvider } from '../contexts/GameContext';
import { GameContainer } from '../components/GameContainer';

const Index = () => {
  return (
    <GameProvider>
      <GameContainer />
    </GameProvider>
  );
};

export default Index;
